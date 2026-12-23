"""Whether a store has a payment to make now: what the dashboard's "payment due" message says."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.subscriptions.constants import SubscriptionStatus
from app.subscriptions.models import BrandSubscription

FIRST = "first"  # the team opened the store before its first payment
SOON = "soon"  # the paid period ends within the days a renewal may be paid
LATE = "late"  # the paid period has ended
AUTOPAY_FAILED = "autopay_failed"  # Razorpay could not take the renewal and is still trying
AUTOPAY_STOPPED = "autopay_stopped"  # Razorpay has given up: the client pays


@dataclass(frozen=True)
class PaymentDue:
    kind: str
    due_at: datetime | None = None
    pauses_at: datetime | None = None  # None: the store does not pause by itself


async def payment_due(
    session: AsyncSession, tenant_id: uuid.UUID, sub: BrandSubscription | None, now: datetime | None = None
) -> PaymentDue | None:
    """None when nothing is owed now, or another message covers it (paused, cancelled, being set up)."""
    from app.lifecycle.go_live import is_live
    from app.subscriptions.billing import PAYMENT_OPENS_BEFORE
    from app.subscriptions.payments import prepaid_payment
    from app.subscriptions.service import in_setup, lapsed, never_paid, pause_date

    now = now or datetime.now(timezone.utc)
    if sub is None or sub.billing_exempt or sub.cancel_at_period_end or lapsed(sub, now):
        return None
    if in_setup(sub) or never_paid(sub):
        if await prepaid_payment(session, tenant_id) is None and await is_live(session, tenant_id):
            return PaymentDue(FIRST)
        return None
    if sub.status == SubscriptionStatus.PAST_DUE.value:
        if sub.autopay_halted_at is not None:
            kind = AUTOPAY_STOPPED
        else:
            kind = AUTOPAY_FAILED if sub.billing_provider == "razorpay" else LATE
        return PaymentDue(kind, sub.past_due_since or sub.current_period_end, pause_date(sub))
    # Razorpay takes its own renewals, and a plan the team set by hand rolls on by itself.
    if sub.status == SubscriptionStatus.ACTIVE.value and sub.billing_provider == "offline":
        end: datetime = sub.current_period_end
        if end - PAYMENT_OPENS_BEFORE <= now:
            return PaymentDue(LATE if end <= now else SOON, end, pause_date(sub))
    return None
