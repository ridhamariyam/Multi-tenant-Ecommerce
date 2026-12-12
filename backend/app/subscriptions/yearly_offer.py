"""The December 2026 yearly offer: pay for 10 months, get 12 (two months free).

Until OFFER_ENDS (midnight, 1 January 2027, India time) Basic and Pro cost ten
times their monthly price a year. From then on a year is eleven months (one
month free). The scheduler runs end_yearly_offer hourly; it changes a plan only
while its yearly price is still the offer price, so a price the operator set by
hand is kept. The cached Razorpay yearly plan is cleared so the next yearly
checkout charges the new price. Brands already paying yearly keep their price.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.subscriptions.models import SubscriptionPlan

OFFER_ENDS = datetime(2026, 12, 31, 18, 30, tzinfo=timezone.utc)  # 1 Jan 2027, 00:00 IST
OFFER_PLANS = ("BASIC", "PRO")
OFFER_MONTHS, AFTER_MONTHS = 10, 11


async def end_yearly_offer(session: AsyncSession, now: datetime | None = None) -> list[str]:
    """After the offer ends, move offer-priced yearly plans to one month free. Returns the plan codes changed."""
    if (now or datetime.now(timezone.utc)) < OFFER_ENDS:
        return []
    plans = (await session.scalars(select(SubscriptionPlan).where(SubscriptionPlan.code.in_(OFFER_PLANS)))).all()
    changed = []
    for plan in plans:
        if plan.monthly_price > 0 and plan.yearly_price == plan.monthly_price * OFFER_MONTHS:
            plan.yearly_price = plan.monthly_price * AFTER_MONTHS
            plan.razorpay_yearly_plan_id = None
            changed.append(plan.code)
    await session.commit()
    return changed
