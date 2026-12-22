"""Plans, a brand's subscription, plan limits and the monthly AI allowance.

Every new brand starts on Basic, unpaid: its dashboard is open and its store private.
Brands pay through Razorpay Subscriptions (app.subscriptions.billing); the
platform team can also set a plan by hand (billing_provider = "manual").
A lapsed subscription (trial over and unpaid, cancelled, or unpaid past the
grace period) PAUSES the brand: its storefront is hidden from the public
(app.tenants.resolver) and the console asks to choose a plan. Nothing is
deleted and the brand's staff keep access; paying reopens the store.
"""

from __future__ import annotations

import uuid
from calendar import monthrange
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.constants import LedgerEntry
from app.ai.models import AiUsageLedger
from app.core.error_codes import BillingErrorCode
from app.core.exceptions import NotFoundError
from app.subscriptions import entitlements
from app.subscriptions.constants import (
    DEFAULT_PLANS,
    NEW_BRAND_PLAN,
    PAST_DUE_GRACE_DAYS,
    BillingPeriod,
    Feature,
    Limit,
    SubscriptionStatus,
)
from app.subscriptions.models import BrandSubscription, SubscriptionPlan



def add_period(moment: datetime, billing_period: str) -> datetime:
    """The end of one paid period starting at `moment`: the same day a month or a year later,
    or that month's last day when it has no such day (31 Jan -> 28 Feb)."""
    year, month = moment.year, moment.month
    if billing_period == BillingPeriod.YEARLY.value:
        year += 1
    else:
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return moment.replace(year=year, month=month, day=min(moment.day, monthrange(year, month)[1]))


async def ensure_default_plans(session: AsyncSession) -> None:
    """Create any missing default plan (the migration does this for real databases)."""
    for plan in DEFAULT_PLANS:
        await session.execute(
            insert(SubscriptionPlan).values(id=uuid.uuid4(), **plan).on_conflict_do_nothing(
                index_elements=["code"]
            )
        )


async def plan_by_code(session: AsyncSession, code: str) -> SubscriptionPlan:
    plan = await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
    if plan is None:
        await ensure_default_plans(session)
        plan = await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
    if plan is None:
        raise NotFoundError("Unknown plan", error_code=BillingErrorCode.PLAN_NOT_FOUND)
    return plan


async def with_plan_tax(session: AsyncSession, price: int) -> tuple[int, int]:
    """(tax, total) in paise for a plan price, using the platform's plan tax setting.

    Prices are final while the setting is 0%; tax is rounded half up.
    """
    from decimal import ROUND_HALF_UP, Decimal

    percent = (await entitlements.platform_settings(session)).plan_tax_percent
    tax = int((Decimal(price) * Decimal(percent) / Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return tax, price + tax


async def start_trial(session: AsyncSession, tenant_id: uuid.UUID) -> BrandSubscription:
    """A new brand's subscription: Basic, nothing paid yet (see never_paid). There is no free trial.

    Added to the caller's transaction. The row still needs a period, which nothing reads until it pays.
    """
    plan = await plan_by_code(session, NEW_BRAND_PLAN)
    trial_days = (await entitlements.platform_settings(session)).trial_days
    now = datetime.now(timezone.utc)
    subscription = BrandSubscription(
        tenant_id=tenant_id,
        plan_id=plan.id,
        status=SubscriptionStatus.TRIALING.value,
        current_period_start=now,
        current_period_end=now + timedelta(days=max(trial_days, 1)),
        trial_used=True,
    )
    session.add(subscription)
    await session.flush()
    return subscription


async def grant_allowance(
    session: AsyncSession, tenant_id: uuid.UUID, plan: SubscriptionPlan, period_start: datetime
) -> None:
    """The plan's AI credits for one period, at most once (unique reference)."""
    if plan.monthly_ai_credits <= 0:
        return
    await session.execute(
        insert(AiUsageLedger)
        .values(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            entry_type=LedgerEntry.GRANT.value,
            credits=plan.monthly_ai_credits,
            reference=f"plan:{plan.code}:{period_start.date().isoformat()}",
            note=f"{plan.name} allowance",
        )
        .on_conflict_do_nothing(constraint="uq_ai_usage_ledger_reference")
    )


class SubscriptionService:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID) -> None:
        self.session = session
        self.tenant_id = tenant_id

    async def current(self) -> tuple[BrandSubscription, SubscriptionPlan] | None:
        """The subscription, rolled forward to the current period (granting its allowance).

        None for a brand that predates plans and was never given one: such a
        brand is not limited (the migration gives every existing brand one).
        """
        row = (
            await self.session.execute(
                select(BrandSubscription, SubscriptionPlan)
                .join(SubscriptionPlan, SubscriptionPlan.id == BrandSubscription.plan_id)
                .where(BrandSubscription.tenant_id == self.tenant_id)
            )
        ).one_or_none()
        if row is None:
            return None
        subscription, plan = row
        now = datetime.now(timezone.utc)
        # Manual plans roll forward by themselves; Razorpay-billed periods
        # move only when Razorpay reports a charge (webhook).
        if subscription.status == SubscriptionStatus.ACTIVE.value and subscription.billing_provider == "manual":
            rolled = False
            while subscription.current_period_end <= now:
                subscription.current_period_start = subscription.current_period_end
                subscription.current_period_end = add_period(subscription.current_period_start, subscription.billing_period)
                rolled = True
            await grant_allowance(self.session, self.tenant_id, plan, subscription.current_period_start)
            if rolled:
                await self.session.flush()
        return subscription, plan

    async def effective_plan(self) -> SubscriptionPlan | None:
        """The plan whose limits apply (None = unlimited, pre-plan brand).

        A lapsed brand keeps its plan's limits; it is paused instead (see paused()).
        """
        current = await self.current()
        return None if current is None else current[1]

    async def paused(self) -> bool:
        """Whether the brand's storefront is closed to the public for non-payment."""
        row = await self.session.scalar(
            select(BrandSubscription).where(BrandSubscription.tenant_id == self.tenant_id)
        )
        return row is not None and lapsed(row)

    async def closed_to_shoppers(self) -> bool:
        """Whether shoppers are turned away: paused, or never paid for (unless the team made it live)."""
        row = await self.session.scalar(
            select(BrandSubscription).where(BrandSubscription.tenant_id == self.tenant_id)
        )
        if row is None:
            return False
        if lapsed(row):
            return True
        if not never_paid(row):
            return False
        from app.lifecycle.go_live import is_live

        return not await is_live(self.session, self.tenant_id)

    async def require_feature(self, feature: Feature) -> None:
        await entitlements.require_feature(self.session, self.tenant_id, feature)

    async def check_limit(self, limit: Limit, *, adding: int = 1, current: int | None = None) -> None:
        """Refuse adding `adding` more of something when the plan's cap would be passed."""
        await entitlements.check_limit(self.session, self.tenant_id, limit, current=current, adding=adding)

    async def usage(self) -> dict[str, int]:
        return await entitlements.usage(self.session, self.tenant_id)

    async def change_plan(
        self, plan_code: str, status: SubscriptionStatus, billing_period: str | None = None
    ) -> BrandSubscription:
        plan = await plan_by_code(self.session, plan_code)
        now = datetime.now(timezone.utc)
        subscription = await self.session.scalar(
            select(BrandSubscription).where(BrandSubscription.tenant_id == self.tenant_id)
        )
        if subscription is None:
            period = billing_period or BillingPeriod.MONTHLY.value
            subscription = BrandSubscription(
                tenant_id=self.tenant_id, plan_id=plan.id, status=status.value, billing_period=period,
                current_period_start=now, current_period_end=add_period(now, period),
            )  # fmt: skip
            self.session.add(subscription)
        else:
            if billing_period:
                subscription.billing_period = billing_period
            if subscription.plan_id != plan.id:
                subscription.current_period_start = now
                subscription.current_period_end = add_period(now, subscription.billing_period)
            subscription.plan_id = plan.id
            subscription.status = status.value
        await self.session.flush()
        await apply_plan_limits(self.session, self.tenant_id)
        if status in {SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIALING}:
            await grant_allowance(self.session, self.tenant_id, plan, subscription.current_period_start)
        await self.session.commit()
        await self.session.refresh(subscription)
        return subscription


def in_setup(subscription: BrandSubscription | None) -> bool:
    """A store the team is building: billed by hand, setup fee paid, first month not paid yet.

    It is not on a free trial (Ecommee gives no free months): the first month is
    paid after the client reviews the finished store. It never pauses by itself.
    A store that has not paid a setup fee either is never_paid.
    """
    return (
        subscription is not None
        and subscription.status == SubscriptionStatus.TRIALING.value
        and subscription.billing_provider == "manual"
        and subscription.setup_fee_paid_at is not None
    )


def never_paid(subscription: BrandSubscription | None) -> bool:
    """Registered, and nothing paid yet. There is no free trial and no deadline.

    The dashboard stays open; shoppers can't see the store until it is paid for
    and live, or the team makes it live unpaid (SubscriptionService.closed_to_shoppers).
    """
    return (
        subscription is not None
        and subscription.status == SubscriptionStatus.TRIALING.value
        and subscription.billing_provider == "manual"
        and subscription.setup_fee_paid_at is None
        and not getattr(subscription, "billing_exempt", False)
    )


def pause_date(subscription: BrandSubscription) -> datetime | None:
    """When the store pauses by itself if nothing more is paid; None: it never does.

    Late payments get PAST_DUE_GRACE_DAYS, or longer if the team gave extra days.
    Stores billed by hand pause only while FEATURE_LATE_PAUSE is on. A plan the
    team set with no payment expected ("manual") rolls on and never pauses.
    """
    from app.core.flags import PlatformFlag, enabled

    if getattr(subscription, "billing_exempt", False) or getattr(subscription, "never_auto_pause", False):
        return None
    if in_setup(subscription) or never_paid(subscription):
        return None
    grace = timedelta(days=PAST_DUE_GRACE_DAYS)
    end, provider = subscription.current_period_end, subscription.billing_provider
    if subscription.status == SubscriptionStatus.PAST_DUE.value:
        date = (subscription.past_due_since or end) + grace
    elif subscription.status == SubscriptionStatus.TRIALING.value:
        # Authorised with Razorpay, first charge at the period's end; allow for retries.
        date = end + grace if provider == "razorpay" else end
    elif subscription.status == SubscriptionStatus.ACTIVE.value and provider == "razorpay":
        # A paid period that ended with no renewal reported (webhook lost or charge never made).
        date = end + grace
    elif subscription.status == SubscriptionStatus.ACTIVE.value and provider == "offline" and enabled(PlatformFlag.LATE_PAUSE):
        date = end + grace
    else:
        return None
    extra = getattr(subscription, "grace_until", None)
    return max(date, extra) if extra is not None else date


def lapsed(subscription: BrandSubscription, now: datetime | None = None) -> bool:
    """Whether the brand is paused: by the team, cancelled, or unpaid too long (pause_date)."""
    now = now or datetime.now(timezone.utc)
    if getattr(subscription, "billing_exempt", False):
        return False  # the platform's demo store: never paused
    if getattr(subscription, "paused_at", None) is not None:
        return True  # paused by the team
    if subscription.status == SubscriptionStatus.CANCELLED.value:
        return True
    if in_setup(subscription):
        return False
    if (
        subscription.cancel_at_period_end
        and subscription.billing_provider != "razorpay"
        and subscription.current_period_end <= now
    ):
        return True  # paid by hand and cancelled by the merchant: closes when the paid period ends
    date = pause_date(subscription)
    return date is not None and date <= now


async def apply_plan_limits(session: AsyncSession, tenant_id: uuid.UUID) -> list[uuid.UUID]:
    """Bring a brand within its (new) plan without deleting anything.

    Products over the limit stay live (only adding more is refused); custom
    domains keep working; locked features are refused by their endpoints.
    Published lookbooks over the limit are hidden (back to draft), newest
    first, so the oldest allowed number stay published. Returns the hidden ids.
    """
    from app.looks.models import Look

    cap = (await entitlements.get_entitlements(session, tenant_id)).limit(Limit.PUBLISHED_LOOKS)
    if cap is None:
        return []
    published = (
        await session.scalars(
            select(Look)
            .where(Look.tenant_id == tenant_id, Look.status == "PUBLISHED")
            .order_by(Look.published_at.desc(), Look.created_at.desc())
        )
    ).all()
    excess = published[: max(len(published) - cap, 0)]
    for look in excess:
        look.status, look.published_at = "DRAFT", None
    if excess:
        await session.flush()
    return [look.id for look in excess]


async def count_rows(session: AsyncSession, model, tenant_id: uuid.UUID, *where) -> int:
    return int(
        await session.scalar(select(func.count()).select_from(model).where(model.tenant_id == tenant_id, *where))
        or 0
    )
