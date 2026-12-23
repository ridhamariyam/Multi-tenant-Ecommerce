"""Custom stores: the rest of the build price, due before going live."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.charges.models import ChargeOrder
from app.charges.service import BUILD, Handler, start
from app.core.exceptions import ConflictError


async def balance(session: AsyncSession, tenant_id: uuid.UUID) -> int:
    """Paise still due for a quoted build (0 when there is none). Tax is added when it is paid."""
    from app.lifecycle.models import StoreSetup
    from app.subscriptions.constants import CUSTOM_PLAN
    from app.subscriptions.models import BrandSubscription, PlanPayment, SubscriptionPlan

    price = await session.scalar(
        select(StoreSetup.build_price)
        .join(BrandSubscription, BrandSubscription.tenant_id == StoreSetup.tenant_id)
        .join(SubscriptionPlan, SubscriptionPlan.id == BrandSubscription.plan_id)
        .where(StoreSetup.tenant_id == tenant_id, StoreSetup.balance_due_first.is_(True), SubscriptionPlan.code == CUSTOM_PLAN)
    )
    if not price:
        return 0
    paid = await session.scalar(select(func.coalesce(func.sum(PlanPayment.setup_fee_amount), 0)).where(PlanPayment.tenant_id == tenant_id))
    return max(0, price - int(paid or 0))


async def begin(session: AsyncSession, tenant_id: uuid.UUID) -> dict:
    from app.subscriptions.models import BrandSubscription
    from app.subscriptions.service import with_plan_tax

    await session.scalar(select(BrandSubscription.id).where(BrandSubscription.tenant_id == tenant_id).with_for_update())  # one at a time
    due = await balance(session, tenant_id)
    if not due:
        raise ConflictError("Nothing is due for your build.")
    tax, total = await with_plan_tax(session, due)
    return await start(session, purpose=BUILD, amount=total, tax=tax, details={"build": due}, label="Rest of your build price", tenant_id=tenant_id)


async def _settled(session: AsyncSession, row: ChargeOrder) -> bool:
    return await balance(session, row.tenant_id) < int(row.details["build"])


async def _apply(session: AsyncSession, row: ChargeOrder, payment_id: str, paid_at: datetime) -> uuid.UUID:
    from app.subscriptions.models import PaymentKind
    from app.subscriptions.payments import record_charge

    await record_charge(
        session, row.tenant_id, kind=PaymentKind.SETUP_FEE, amount=row.amount, paid_at=paid_at, reference=payment_id, provider="razorpay",
        note="Rest of the build price, paid online",
    )  # fmt: skip
    return row.tenant_id


HANDLER = Handler(_settled, _apply)
