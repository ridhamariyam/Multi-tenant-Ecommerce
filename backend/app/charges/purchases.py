"""Bought once from the dashboard: connecting an own domain (Basic), and a template level.

The client chooses a level, never a template: the design is agreed with the team, who
build it privately (app.themes.service.build_privately) and switch when the client is happy.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.charges.models import ChargeOrder
from app.charges.service import DOMAIN, Handler, addons, give, start
from app.client_links import prices
from app.core import flags
from app.core.exceptions import ConflictError, PermissionDeniedError, ValidationError
from app.subscriptions.constants import Feature

DOMAIN_NOTE = "You buy the domain in your own name and pay the domain company for it, including every renewal."


async def _level(session: AsyncSession, tenant_id: uuid.UUID) -> str:
    row = (await addons(session, tenant_id)).get("template")
    return row.detail if row is not None and row.detail in prices.LEVELS else prices.DEFAULT


async def may_use(session: AsyncSession, tenant_id: uuid.UUID, template: str) -> bool:
    """Whether the store has paid for this design's level (or a higher one). Everything is open while levels aren't sold."""
    from app.subscriptions.constants import CUSTOM_PLAN
    from app.subscriptions.entitlements import get_entitlements

    if not flags.enabled(flags.PlatformFlag.PAID_EXTRAS):
        return True
    ent = await get_entitlements(session, tenant_id)
    if ent.unrestricted or ent.exempt or ent.plan_code == CUSTOM_PLAN:
        return True  # the platform's demo store; a Custom store's design is in its quote
    order = list(prices.LEVELS)
    return order.index(prices.level_of(template)) <= order.index(await _level(session, tenant_id))


async def require_level(session: AsyncSession, tenant_id: uuid.UUID, template: str) -> None:
    if not await may_use(session, tenant_id, template):
        name = prices.item_name(f"level:{prices.level_of(template)}")
        raise PermissionDeniedError(f"This design needs the {name}, paid once. You can add it under Plan & billing.")


async def offers(session: AsyncSession, tenant_id: uuid.UUID) -> dict[str, Any] | None:
    """What the store can buy once, and what it has. None while this is switched off."""
    from app.subscriptions.entitlements import get_entitlements

    if not flags.enabled(flags.PlatformFlag.PAID_EXTRAS):
        return None
    ent, listed = await get_entitlements(session, tenant_id), await prices.items(session)
    level = await _level(session, tenant_id)
    ranked = await prices.levels(session)
    now = dict(ranked)[level]
    return {
        "domain": {"included": ent.has(Feature.CUSTOM_DOMAINS), "price": listed["domain:BASIC"].amount, "note": DOMAIN_NOTE},
        "level": level, "level_name": prices.LEVELS[level][0],
        "levels": [{"key": k, "name": prices.LEVELS[k][0], "description": prices.LEVELS[k][1], "amount": a} for k, a in ranked if a > now],
    }  # fmt: skip


async def begin(session: AsyncSession, tenant_id: uuid.UUID, what: str, level: str | None = None) -> dict:
    """The Razorpay order for it, at the server's price. Commits."""
    from app.subscriptions.models import BrandSubscription
    from app.subscriptions.service import lapsed, never_paid, with_plan_tax

    flags.require_enabled(flags.PlatformFlag.PAID_EXTRAS)
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id).with_for_update())  # one at a time
    if sub is None or sub.billing_exempt:
        raise ConflictError("This store is not billed.")
    if never_paid(sub) or lapsed(sub):
        raise ConflictError("Please pay for your plan first.")
    offer = await offers(session, tenant_id)
    if what == DOMAIN:
        if offer["domain"]["included"]:
            raise ConflictError("You can already connect your own domain.")
        price, details, label = offer["domain"]["price"], {}, "Connect your own domain"
    else:
        choice = next((o for o in offer["levels"] if o["key"] == level), None)
        if choice is None:
            raise ValidationError("Choose one of the template levels shown.")
        price, details, label = choice["amount"], {"level": level}, prices.item_name(f"level:{level}")
    tax, total = await with_plan_tax(session, price)
    return await start(session, purpose=what, amount=total, tax=tax, details={**details, "price": price}, label=label, tenant_id=tenant_id)


async def _domain_settled(session: AsyncSession, row: ChargeOrder) -> bool:
    return "own_domain" in await addons(session, row.tenant_id)


async def _template_settled(session: AsyncSession, row: ChargeOrder) -> bool:
    return await _level(session, row.tenant_id) == row.details["level"]


async def _record(session: AsyncSession, row: ChargeOrder, payment_id: str, paid_at: datetime, kind, title: str, body: str) -> uuid.UUID:
    from app.lifecycle.models import NOTE_PURCHASE
    from app.lifecycle.service import notify
    from app.subscriptions.payments import record_charge
    from app.tenants.models import Tenant

    await record_charge(session, row.tenant_id, kind=kind, amount=row.amount, paid_at=paid_at, reference=payment_id, provider="razorpay", note="Paid from the dashboard")
    name = await session.scalar(select(Tenant.name).where(Tenant.id == row.tenant_id))
    await notify(session, NOTE_PURCHASE, row.tenant_id, f"{name} {title}", body, key=f"purchase:{row.id}")
    return row.tenant_id


async def _domain_paid(session: AsyncSession, row: ChargeOrder, payment_id: str, paid_at: datetime) -> uuid.UUID:
    from app.subscriptions.models import PaymentKind

    await give(session, row.tenant_id, "own_domain", price=row.details["price"])
    return await _record(session, row, payment_id, paid_at, PaymentKind.DOMAIN_SERVICE, "paid to connect their own domain",
                         "They can add it under Own domain in their dashboard. Help them if they ask.")  # fmt: skip


async def _template_paid(session: AsyncSession, row: ChargeOrder, payment_id: str, paid_at: datetime) -> uuid.UUID:
    from app.subscriptions.models import PaymentKind

    level = row.details["level"]
    await give(session, row.tenant_id, "template", detail=level, price=row.details["price"])
    return await _record(session, row, payment_id, paid_at, PaymentKind.TEMPLATE, f"bought the {prices.item_name(f'level:{level}')}",
                         "Agree the design with them, build it privately from their page in Super admin, send the preview, then switch.")  # fmt: skip


DOMAIN_HANDLER = Handler(_domain_settled, _domain_paid)
TEMPLATE_HANDLER = Handler(_template_settled, _template_paid)
