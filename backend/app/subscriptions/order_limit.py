"""The monthly order limit: a SOFT limit.

A shopper's order is never refused because of it. When a brand goes over its
plan's orders a month, the order is accepted as usual; the merchant sees an
upgrade banner in the console (GET /brand/billing `order_limit`) and the owner
gets one email for that month (outbox dedupe key per brand and month).

What counts: every order placed this calendar month (UTC, the same month key
as message metering), except online orders whose payment never went through
(still PENDING or FAILED): an abandoned Razorpay checkout is not an order the
merchant has to fulfil.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import and_, func, not_, select
from sqlalchemy.ext.asyncio import AsyncSession

log = logging.getLogger(__name__)


def month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def orders_this_month(session: AsyncSession, tenant_id: uuid.UUID, *, now: datetime | None = None) -> int:
    from app.orders.constants import PaymentMethod, PaymentStatus
    from app.orders.models import Order

    unpaid_online = and_(
        Order.payment_method != PaymentMethod.CASH_ON_DELIVERY.value,
        Order.payment_status.in_((PaymentStatus.PENDING.value, PaymentStatus.FAILED.value)),
    )
    return int(
        await session.scalar(
            select(func.count()).select_from(Order).where(
                Order.tenant_id == tenant_id, Order.created_at >= month_start(now), not_(unpaid_online)
            )
        )
        or 0
    )


async def notice(session: AsyncSession, tenant_id: uuid.UUID) -> dict | None:
    """The console banner once the brand reaches its orders a month (None before that)."""
    from app.subscriptions.constants import Limit
    from app.subscriptions.entitlements import get_entitlements, upgrade_plans

    ent = await get_entitlements(session, tenant_id)
    cap = ent.limit(Limit.ORDERS)
    if cap is None:
        return None
    used = await orders_this_month(session, tenant_id)
    if used < cap:
        return None
    # The cheapest plan above this one whose order limit fits this month's orders.
    target = next(
        (
            plan for plan in await upgrade_plans(session)
            if plan.monthly_price > ent.monthly_price and (plan.monthly_order_limit is None or plan.monthly_order_limit >= used)
        ),
        None,
    )  # fmt: skip
    return {
        "used": used,
        "limit": cap,
        "plan_name": ent.plan_name,
        "upgrade_plan": target.code if target else None,
        "upgrade_plan_name": target.name if target else None,
    }


async def after_order_placed(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    """Called inside the order's transaction. Queues the owner's monthly email once.

    Never raises: a problem here must not cost the shopper their order. Runs in
    a savepoint so a failure leaves the order's transaction usable.
    """
    try:
        async with session.begin_nested():
            info = await notice(session, tenant_id)
            if info is not None:
                await _email_owner(session, tenant_id, info)
                await _tell_team(session, tenant_id, info["used"], info["limit"], 100)
            else:
                await _nearly_at_limit(session, tenant_id)
    except Exception:  # noqa: BLE001 - see docstring
        log.exception("order limit check failed", extra={"tenant_id": str(tenant_id)})


async def _nearly_at_limit(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    from app.notifications.client_notices import orders_nearly_at_limit
    from app.subscriptions.constants import Limit
    from app.subscriptions.entitlements import get_entitlements

    ent = await get_entitlements(session, tenant_id)
    cap = ent.limit(Limit.ORDERS)
    if cap:
        used = await orders_this_month(session, tenant_id)
        await orders_nearly_at_limit(session, tenant_id, used, cap, ent.plan_name)
        if used * 100 >= cap * 80:
            await _tell_team(session, tenant_id, used, cap, 80)


async def _tell_team(session: AsyncSession, tenant_id: uuid.UUID, used: int, cap: int, mark: int) -> None:
    """The Ecommee team's inbox: once per store, month and mark (80% / 100%)."""
    from app.lifecycle.models import NOTE_ORDER_LIMIT
    from app.lifecycle.service import notify
    from app.subscriptions.entitlements import current_period_key
    from app.tenants.models import Tenant

    name = await session.scalar(select(Tenant.name).where(Tenant.id == tenant_id))
    await notify(
        session, NOTE_ORDER_LIMIT, tenant_id, f"{name}: {used:,} of {cap:,} orders this month ({mark}%)",
        "Orders are still accepted. Suggest an upgrade if it keeps up.",
        key=f"order-limit:{tenant_id}:{current_period_key()}:{mark}",
    )  # fmt: skip


async def _email_owner(session: AsyncSession, tenant_id: uuid.UUID, info: dict) -> None:
    from app.core.config import get_settings
    from app.notifications import email
    from app.notifications.platform_emails import owner_address
    from app.subscriptions.entitlements import current_period_key

    to, brand = await owner_address(session, tenant_id)
    if not to:
        return
    upgrade = info["upgrade_plan_name"]
    headline = f"{brand} has reached {info['limit']:,} orders this month"
    paragraphs = [
        f"Congratulations: {brand} has taken {info['used']:,} orders this month. Your {info['plan_name']} plan "
        f"includes {info['limit']:,} orders a month.",
        "Every order is still being accepted: your shoppers won't notice anything.",
        f"Upgrade to {upgrade} so your plan keeps up with your sales." if upgrade else "Talk to us about a plan that fits.",
    ]
    await email.enqueue(
        session, kind="order-limit", dedupe_key=f"order-limit:{tenant_id}:{current_period_key()}", to=to,
        subject=headline, text="\n\n".join([headline, *paragraphs]),
        html_body=email.ecommee_html(headline, paragraphs, ("See plans", f"{get_settings().console_base_url}/billing")),
        tenant_id=tenant_id,
    )  # fmt: skip
