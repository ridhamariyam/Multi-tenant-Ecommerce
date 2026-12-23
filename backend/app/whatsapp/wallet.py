"""Adding money to a store's WhatsApp wallet: a one-time Razorpay payment (app.charges)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.charges.models import ChargeOrder
from app.charges.service import WALLET, Handler, start
from app.whatsapp import service


async def begin(session: AsyncSession, tenant_id: uuid.UUID, amount: int) -> dict:
    """The Razorpay order. Plan tax, if the platform has one, is added on top. Commits."""
    from app.subscriptions.models import BrandSubscription
    from app.subscriptions.service import with_plan_tax

    await service.require(session, tenant_id)
    service.check_top_up(amount)
    await session.scalar(select(BrandSubscription.id).where(BrandSubscription.tenant_id == tenant_id).with_for_update())  # one at a time
    tax, total = await with_plan_tax(session, amount)
    return await start(session, purpose=WALLET, amount=total, tax=tax, details={"credit": amount}, label="WhatsApp messages", tenant_id=tenant_id)


async def _settled(session: AsyncSession, row: ChargeOrder) -> bool:
    return False  # each top-up is its own payment


async def _paid(session: AsyncSession, row: ChargeOrder, payment_id: str, paid_at: datetime) -> uuid.UUID:
    from app.subscriptions.models import PaymentKind
    from app.subscriptions.payments import record_charge

    await service.top_up(session, row.tenant_id, row.details["credit"], f"topup:{payment_id}"[:100])
    await record_charge(
        session, row.tenant_id, kind=PaymentKind.WALLET, amount=row.amount, paid_at=paid_at, reference=payment_id, provider="razorpay",
        note="Money added for WhatsApp messages",
    )  # fmt: skip
    return row.tenant_id


HANDLER = Handler(_settled, _paid)
