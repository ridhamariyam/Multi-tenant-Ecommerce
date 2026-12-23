"""Make live: the one action that opens a store. Both Super admin screens use it.

It opens the store to shoppers, starts the period paid before launch, moves the
stage (and the sign-up, if there is one) to Live and emails the owner, once.
Doing it again finishes whatever was missing and changes nothing else.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.error_codes import BillingErrorCode
from app.core.exceptions import ConflictError, NotFoundError
from app.lifecycle import models as m
from app.lifecycle import service


async def is_live(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    """Whether the team made this store live (its sign-up, or its stage)."""
    from app.onboarding.models import LIVE as APPLICATION_LIVE, StoreApplication

    if await session.scalar(select(StoreApplication.status).where(StoreApplication.tenant_id == tenant_id)) == APPLICATION_LIVE:
        return True
    return await session.scalar(select(m.StoreSetup.live_at).where(m.StoreSetup.tenant_id == tenant_id)) is not None


async def make_live(session: AsyncSession, tenant_id: uuid.UUID, *, confirm_unpaid: bool = False) -> bool:
    """Open the store. Returns False when it was already fully live. Does not commit.

    With no first payment recorded it refuses (FIRST_PAYMENT_MISSING) until confirmed.
    """
    from app.notifications.client_notices import store_live
    from app.onboarding.models import LIVE as APPLICATION_LIVE, StoreApplication
    from app.stores.models import Store
    from app.subscriptions.models import BrandSubscription
    from app.subscriptions.payments import first_period_paid
    from app.tenants.models import Tenant

    setup = await service.get_setup(session, tenant_id, lock=True)  # two clicks at once: one after the other
    store = await session.scalar(select(Store).where(Store.tenant_id == tenant_id))
    if store is None:
        raise NotFoundError("This client has no store yet")
    application = await session.scalar(select(StoreApplication).where(StoreApplication.tenant_id == tenant_id))
    signed_up_waiting = application is not None and application.status != APPLICATION_LIVE
    if store.published and setup.stage == m.LIVE and not signed_up_waiting:
        return False

    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id))
    # A store on Razorpay automatic payments has paid, even before its first charge is reported to us.
    paid = (sub is not None and (sub.billing_exempt or sub.billing_provider == "razorpay")) or await first_period_paid(session, tenant_id)
    if not paid and not confirm_unpaid:
        name = await session.scalar(select(Tenant.name).where(Tenant.id == tenant_id))
        raise ConflictError(
            f"No first payment is recorded for {name}. Make it live anyway?", error_code=BillingErrorCode.FIRST_PAYMENT_MISSING
        )

    from app.charges.build import balance

    due = await balance(session, tenant_id)
    if due:
        raise ConflictError(f"₹{due / 100:,.0f} of the build price is still due. It must be paid before this store goes live.")

    now = datetime.now(timezone.utc)
    first_time = store.published_at is None or signed_up_waiting
    if not store.published:
        store.published = True
        store.published_at = store.published_at or now
    if application is not None and signed_up_waiting:
        application.status, application.live_at, application.review_note = APPLICATION_LIVE, now, None
    await service.went_live(session, tenant_id, now)
    if first_time:  # a store the owner already had open is not announced again
        await store_live(session, tenant_id)
    return True
