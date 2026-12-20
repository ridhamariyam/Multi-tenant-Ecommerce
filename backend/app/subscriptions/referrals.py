"""Referrals: refer a brand, get a month free once it has paid.

Every brand's referral link is the console's sign-up page with its store
address as the code (…/register?ref=yourbrand). A brand that registers with
it is recorded against the referrer (never the referrer itself, nor another
brand of the same owner).

The reward is settled by a scheduler job (settle, every 10 minutes):
- earned as soon as the referred brand has paid its setup fee (at sign-up,
  or recorded by the team). Setup fees are not refundable, so a later refund
  of the referred brand's month does not take the reward back;
- given when the referrer is on a paid, active plan: a brand paying by
  recorded (manual) payments has its paid period extended by one month; a
  brand on Razorpay Subscriptions gets one month of its plan price refunded
  from its latest charge (Razorpay keeps charging on its own schedule).
A brand still on its free trial keeps the reward until it pays.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.subscriptions.constants import BillingPeriod, SubscriptionStatus
from app.subscriptions.models import BrandSubscription, PaymentKind, PlanPayment, PlanRefund, ReferralReward
from app.subscriptions.service import add_period

logger = logging.getLogger(__name__)

RAZORPAY_LOOKBACK = timedelta(days=40)  # a free month comes out of a charge this recent
REASON = "Referral reward: one month free"


async def record_signup(session: AsyncSession, *, code: str | None, referred_tenant_id: uuid.UUID, owner_account_id: uuid.UUID) -> bool:
    """Record that a new brand registered with `code` (a store address). Unknown codes are ignored."""
    from app.stores.models import Store
    from app.tenants.models import Tenant

    code = (code or "").strip().lower()
    if not code:
        return False
    row = (
        await session.execute(
            select(Tenant.id, Tenant.owner_account_id)
            .join(Store, Store.tenant_id == Tenant.id)
            .where(Store.subdomain == code, Tenant.is_active.is_(True))
        )
    ).first()
    if row is None or row.id == referred_tenant_id or row.owner_account_id == owner_account_id:
        return False
    session.add(ReferralReward(referrer_tenant_id=row.id, referred_tenant_id=referred_tenant_id))
    await session.flush()
    return True


async def _refunded(session: AsyncSession, payment: PlanPayment) -> int:
    from app.subscriptions.payments import refunded_so_far

    return await refunded_so_far(session, payment)


async def _earn(session: AsyncSession, reward: ReferralReward, now: datetime) -> bool:
    """Earned once the referred brand has paid its setup fee (not refundable), at sign-up or by hand."""
    paid = await session.scalar(
        select(BrandSubscription.setup_fee_paid_at).where(BrandSubscription.tenant_id == reward.referred_tenant_id)
    )
    if paid is None:
        paid = await session.scalar(
            select(PlanPayment.paid_at)
            .where(
                PlanPayment.tenant_id == reward.referred_tenant_id,
                (PlanPayment.setup_fee_amount > 0) | (PlanPayment.kind == PaymentKind.SETUP_FEE.value),
            )
            .order_by(PlanPayment.paid_at)
            .limit(1)
        )
    if paid is None or paid > now:
        return False
    reward.status, reward.earned_at = "earned", now
    return True


async def _give(session: AsyncSession, reward: ReferralReward, now: datetime) -> bool:
    from app.subscriptions import billing
    from app.subscriptions.payments import plan_price
    from app.subscriptions.service import plan_by_code

    sub = await session.scalar(
        select(BrandSubscription).where(BrandSubscription.tenant_id == reward.referrer_tenant_id).with_for_update()
    )
    if sub is None or sub.status != SubscriptionStatus.ACTIVE.value:
        return False  # on trial, lapsed or cancelled: wait until it pays
    if sub.billing_provider != "razorpay":
        sub.current_period_end = add_period(sub.current_period_end, BillingPeriod.MONTHLY.value)
        reward.status, reward.given_at, reward.given_how = "given", now, "extended"
        return True

    used = select(ReferralReward.given_payment_id).where(ReferralReward.given_payment_id.is_not(None))
    charge = await session.scalar(
        select(PlanPayment)
        .where(
            PlanPayment.tenant_id == reward.referrer_tenant_id,
            PlanPayment.kind == PaymentKind.PLAN.value,
            PlanPayment.provider == "razorpay",
            PlanPayment.paid_at >= now - RAZORPAY_LOOKBACK,
            PlanPayment.id.not_in(used),
        )
        .order_by(PlanPayment.paid_at.desc())
        .limit(1)
    )
    if charge is None:
        return False  # no recent charge to take it from: try again after the next one
    month, _ = await plan_price(session, reward.referrer_tenant_id, await plan_by_code(session, charge.plan_code), "monthly")
    amount = min(month, charge.subscription_amount - await _refunded(session, charge))
    if amount <= 0:
        return False
    refund_id = await billing.refund_payment(charge.reference, amount, {"key": f"referral-{reward.id}", "reason": REASON})
    session.add(PlanRefund(
        tenant_id=charge.tenant_id, payment_id=charge.id, amount=amount, refunded_at=now,
        reference=refund_id[:100], reason=REASON, outside_window=False, recorded_by="referrals",
    ))  # fmt: skip
    reward.status, reward.given_at, reward.given_how = "given", now, "refunded"
    reward.given_payment_id, reward.refund_reference = charge.id, refund_id[:100]
    return True


async def settle(session: AsyncSession, now: datetime | None = None) -> dict[str, int]:
    """Earn and give what is due. Commits after each reward, so one failure never undoes another.

    Does nothing while FEATURE_REFERRALS is off (no refunds, no extensions).
    """
    from app.core import flags

    counts = {"earned": 0, "given": 0, "failed": 0}
    if not flags.enabled(flags.PlatformFlag.REFERRALS):
        return counts
    now = now or datetime.now(timezone.utc)
    waiting = (await session.scalars(select(ReferralReward.id).where(ReferralReward.status.in_(("signed_up", "earned"))))).all()
    for reward_id in waiting:
        reward = await session.get(ReferralReward, reward_id, with_for_update=True)
        try:
            if reward.status == "signed_up" and await _earn(session, reward, now):
                counts["earned"] += 1
            if reward.status == "earned" and await _give(session, reward, now):
                counts["given"] += 1
            await session.commit()
        except Exception:  # noqa: BLE001 - one bad reward must not stop the rest
            await session.rollback()
            counts["failed"] += 1
            logger.exception("referral reward %s could not be settled", reward_id)
    return counts


async def summary(session: AsyncSession, tenant_id: uuid.UUID) -> list[tuple[ReferralReward, str]]:
    """This brand's referrals, newest first, with each referred brand's name."""
    from app.tenants.models import Tenant

    rows = (
        await session.execute(
            select(ReferralReward, Tenant.name)
            .join(Tenant, Tenant.id == ReferralReward.referred_tenant_id)
            .where(ReferralReward.referrer_tenant_id == tenant_id)
            .order_by(ReferralReward.created_at.desc())
        )
    ).all()
    return [(r, name) for r, name in rows]
