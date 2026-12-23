"""Deleting a client from Super admin.

- A client with no payments and no orders is deleted for good: the store, everything in it, its files,
  and the logins of people who have nothing else at Ecommee. Its web address is free again.
- Anyone else is closed instead: shop and dashboard shut, automatic payments stopped at Razorpay, no more
  emails. Payments, invoices and orders are kept (tax, disputes), and the store can be reopened.

Nothing is deleted or closed while an automatic payment could still charge: if Razorpay can't confirm
that it has stopped, the whole step is refused and nothing changes. The tables that hold money refuse
to lose their store (ondelete RESTRICT), so a new kind of record is safe even if HISTORY misses it.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, ConflictError, ValidationError
from app.core.storage import PENDING_PREFIX, PRIVATE_PREFIX, StorageError, get_storage
from app.models.base import Base
from app.tenants.constants import BrandStatus
from app.tenants.models import Tenant

log = logging.getLogger(__name__)

HAS_HISTORY = "This client has payments or orders, so their records are kept. Close the client instead."
PAYING_NOW = timedelta(hours=1)


async def protected(session: AsyncSession, tenant: Tenant) -> str | None:
    """Why this store can never be deleted or closed here, or None."""
    from app.subscriptions.models import BrandSubscription

    if tenant.slug == get_settings().seed_tenant_slug.strip().lower():
        return "This is Ecommee's own store."
    if await session.scalar(select(BrandSubscription.billing_exempt).where(BrandSubscription.tenant_id == tenant.id)):
        return "This is the demo store, or a store that is never billed. It can't be deleted."
    return None


async def history(session: AsyncSession, tenant_id: uuid.UUID) -> list[str]:
    """What must be kept about this client, in plain words; empty when it can be deleted for good."""
    from app.charges.models import ChargeOrder
    from app.orders.models import Order, OrderInvoice
    from app.partners.models import CommissionContract, CustomerAttribution, LedgerEntry, PartnerAlert
    from app.payments.models import Payment
    from app.subscriptions.models import PackOrder, PlanPayment, PlanRefund, ReferralReward, SignupOrder, SubscriptionCheckout
    from app.whatsapp.models import WhatsAppWalletEntry
    from app.whatsapp_orders.models import WhatsAppOrderRequest

    of = lambda model, *where: select(func.count()).select_from(model).where(model.tenant_id == tenant_id, *where)  # noqa: E731
    paid = ("PAID", "DUPLICATE")
    checks = (
        ("payments to Ecommee", (
            of(PlanPayment), of(PlanRefund), of(ChargeOrder, ChargeOrder.status.in_(paid)), of(SignupOrder, SignupOrder.status.in_(paid)),
            of(PackOrder, PackOrder.status == "PAID"), of(SubscriptionCheckout, SubscriptionCheckout.status == "DUPLICATE"), of(WhatsAppWalletEntry),
        )),
        ("shop orders", (of(Order), of(OrderInvoice), of(Payment), of(WhatsAppOrderRequest))),
        ("partner or referral records", (
            of(CustomerAttribution), of(CommissionContract), of(LedgerEntry), of(PartnerAlert),
            select(func.count()).select_from(ReferralReward).where(or_(ReferralReward.referred_tenant_id == tenant_id, ReferralReward.referrer_tenant_id == tenant_id)),
        )),
    )  # fmt: skip
    found = []
    for words, queries in checks:
        for query in queries:
            if await session.scalar(query):
                found.append(words)
                break
    return found


def check_name(tenant: Tenant, typed: str) -> None:
    if " ".join(typed.split()).casefold() != " ".join(tenant.name.split()).casefold():
        raise ValidationError("Type the store's name exactly to confirm.", details=[{"field": "confirm_name", "message": f"Type {tenant.name}"}])


async def _refuse_while_paying(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    from app.charges.models import ChargeOrder
    from app.subscriptions.models import PackOrder, SignupOrder

    since = datetime.now(timezone.utc) - PAYING_NOW
    for model, waiting in ((ChargeOrder, "OPEN"), (SignupOrder, "OPEN"), (PackOrder, "CREATED")):
        if await session.scalar(select(model.id).where(model.tenant_id == tenant_id, model.status == waiting, model.created_at > since).limit(1)):
            raise ConflictError("This client started a payment in the last hour. Wait an hour, so a payment on its way isn't lost, then try again.")


async def _stop_automatic_payments(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    """End every automatic payment at Razorpay, or raise. Lets go of the store's own first (caller commits)."""
    from app.subscriptions import autopay, billing
    from app.subscriptions.models import BrandSubscription, SubscriptionCheckout

    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id).with_for_update())
    rows = (await session.scalars(
        select(SubscriptionCheckout).where(SubscriptionCheckout.tenant_id == tenant_id, SubscriptionCheckout.stopped_at.is_(None)).with_for_update()
    )).all()  # fmt: skip
    ids = {row.razorpay_subscription_id for row in rows}
    if sub is not None and sub.external_subscription_id:
        ids.add(sub.external_subscription_id)
        sub.billing_provider = "offline"
        sub.external_subscription_id = sub.provider_event_at = None
        await session.flush()
    for external in ids:
        try:
            remote = await billing._call("GET", f"/subscriptions/{external}")
            stopped = str(remote.get("status") or "").lower() in billing._TERMINAL_REMOTE_STATES or await autopay.stop(external, tenant_id)
        except AppError:
            stopped = False
        if not stopped:
            raise ConflictError("Razorpay did not confirm that this client's automatic payment has stopped, so nothing was changed. Please try again in a few minutes.")
    now = datetime.now(timezone.utc)
    for row in rows:
        row.stopped_at = now
        if row.status == autopay.OPEN:
            row.status = autopay.CLOSED


async def close(session: AsyncSession, tenant: Tenant) -> None:
    """Shut the shop and the dashboard and stop billing; every record stays. The caller commits."""
    from app.subscriptions.models import BrandSubscription

    if tenant.closed_at is not None:
        raise ConflictError("This client is already closed.")
    await _refuse_while_paying(session, tenant.id)
    await _stop_automatic_payments(session, tenant.id)
    now = datetime.now(timezone.utc)
    await session.execute(update(BrandSubscription).where(BrandSubscription.tenant_id == tenant.id).values(cancel_at_period_end=True))
    tenant.status, tenant.is_active = BrandStatus.SUSPENDED.value, False
    tenant.closed_at = tenant.suspended_at = now
    tenant.suspension_reason = "Closed by the Ecommee team"


async def reopen(session: AsyncSession, tenant: Tenant) -> None:
    """The part of reinstating that only a closed client needs. The caller commits."""
    from app.subscriptions.models import BrandSubscription

    tenant.closed_at = None
    await session.execute(update(BrandSubscription).where(BrandSubscription.tenant_id == tenant.id).values(cancel_at_period_end=False))


def _tenant_tables():
    """Every table holding a store's rows, children first. Tables that must be kept are left to the database to refuse."""
    from app.charges.models import ChargeOrder

    for table in reversed(Base.metadata.sorted_tables):
        if table.name == "tenants" or "tenant_id" not in table.c or table.name in ("billing_webhook_events", "platform_audit_events", "client_links"):
            continue
        kept = any(fk.column.table.name == "tenants" and fk.ondelete == "RESTRICT" for fk in table.c.tenant_id.foreign_keys)
        if not kept or table.name == ChargeOrder.__tablename__:
            yield table


async def delete_for_good(session: AsyncSession, tenant: Tenant) -> int:
    """Delete the store and everything in it. Commits, then removes its files. Returns how many logins went too."""
    from app.brands.models import BrandMember
    from app.charges.models import ChargeOrder
    from app.lifecycle.models import Salesperson
    from app.merchants.models import MerchantAccount

    tenant_id = tenant.id
    if await history(session, tenant_id):
        raise ConflictError(HAS_HISTORY)
    await _refuse_while_paying(session, tenant_id)
    await _stop_automatic_payments(session, tenant_id)
    people = (await session.scalars(select(BrandMember.account_id).where(BrandMember.tenant_id == tenant_id))).all()
    if tenant.owner_account_id:
        people = [*people, tenant.owner_account_id]
    try:
        await session.flush()
        for table in _tenant_tables():
            rows = delete(table).where(table.c.tenant_id == tenant_id)
            if table.name == ChargeOrder.__tablename__:
                rows = rows.where(table.c.status.in_(("OPEN", "SUPERSEDED")))
            await session.execute(rows)
        await session.execute(delete(Tenant).where(Tenant.id == tenant_id).execution_options(synchronize_session=False))
        gone = await session.execute(
            delete(MerchantAccount)
            .where(
                MerchantAccount.id.in_(set(people)),
                MerchantAccount.is_platform_admin.is_(False),
                ~select(BrandMember.id).where(BrandMember.account_id == MerchantAccount.id).exists(),
                ~select(Salesperson.id).where(Salesperson.account_id == MerchantAccount.id).exists(),
            )
            .execution_options(synchronize_session=False)
        )
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        log.warning("client not deleted: a record refused", extra={"tenant_id": str(tenant_id)})
        raise ConflictError(HAS_HISTORY) from exc
    for prefix in (f"{tenant_id}/", f"{PRIVATE_PREFIX}/{tenant_id}/", f"{PENDING_PREFIX}/{tenant_id}/"):
        try:
            await get_storage().delete_prefix(prefix)
        except StorageError:  # the store is gone either way; files nobody links to are left behind
            log.exception("files of a deleted client were not removed", extra={"prefix": prefix})
    return gone.rowcount
