"""Plan payments: what a brand owes, what it paid, refunds.

- Every brand pays its plan's list price (a Custom brand: its own quote).
  There are no discounts or launch prices.
- The one-time setup fee (per plan: ₹500 on Basic and Pro) is due
  with the first payment on a plan that has one, once per brand: a Basic
  brand moving to Pro pays it then.
- Sign-up (from 19 Dec 2026) takes the setup fee and the first month in one
  payment, recorded as one plan payment with the two amounts kept apart. That
  month is prepaid: the store stays in setup while the team builds it, and the
  month starts when the store moves to first payment or live
  (start_prepaid_plan), so build and review days are not billed.
- Tax: the platform's plan tax setting (0% by default: prices are final).
- Two ways in: Razorpay Subscriptions (recorded from the charge webhook) and
  manual payments an operator records (payment link, UPI, bank transfer),
  until Subscriptions are proven live. A manual payment activates or extends
  the plan by one period; it lapses like any other (7 days after the period
  ends unpaid the store pauses; nothing is deleted).
- Refunds: only the brand's first plan payment (its first month or year),
  until the end of the day after its store goes live, India time (the
  subscription part; the setup fee never is). Any other refund needs an
  explicit operator override and is flagged.
- Every payment has a kind: plan, setup_fee, pack or domain_service. Only
  plan payments carry a subscription amount, extend a plan or are refunded
  here; one-time charges are recorded with record_charge.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.error_codes import BillingErrorCode
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.subscriptions import entitlements, extras
from app.subscriptions.constants import CUSTOM_PLAN, SubscriptionStatus
from app.subscriptions.models import (
    BrandSubscription,
    CustomPlanTerms,
    PaymentKind,
    PlanPayment,
    PlanRefund,
    SubscriptionPlan,
)
from app.subscriptions.service import add_period, grant_allowance, plan_by_code

OFFLINE = "offline"  # billing_provider of a plan paid by recorded (manual) payments


@dataclass(frozen=True)
class Quote:
    plan_code: str
    billing_period: str
    subscription_amount: int
    setup_fee: int
    tax: int
    extras: int = 0  # the part of subscription_amount that is extras

    @property
    def total(self) -> int:
        return self.subscription_amount + self.setup_fee + self.tax


def _tax(amount: int, percent: Decimal) -> int:
    return int((Decimal(amount) * percent / Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _tax_inside(amount: int, percent: Decimal) -> int:
    """The tax part of a tax-inclusive amount (0 while the rate is 0%)."""
    return amount - int((Decimal(amount) * 100 / (100 + percent)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


async def is_first_plan_payment(session: AsyncSession, payment: PlanPayment) -> bool:
    """The brand's first month (or year): the only payment the refund rule covers."""
    if payment.kind != PaymentKind.PLAN.value:
        return False
    first = await session.scalar(
        select(PlanPayment.id)
        .where(PlanPayment.tenant_id == payment.tenant_id, PlanPayment.kind == PaymentKind.PLAN.value)
        .order_by(PlanPayment.paid_at, PlanPayment.created_at)
        .limit(1)
    )
    return first == payment.id


async def refund_deadline(session: AsyncSession, payment: PlanPayment) -> datetime | None:
    """When the refund of a first plan payment closes: the end of the day after the store went live, India time.

    None for any other payment, and while the store is not live yet (no closing date is known).
    """
    from app.lifecycle.models import StoreSetup
    from app.lifecycle.service import IST

    if not await is_first_plan_payment(session, payment):
        return None
    live_at = await session.scalar(select(StoreSetup.live_at).where(StoreSetup.tenant_id == payment.tenant_id))
    if live_at is None:
        return None
    return datetime.combine(live_at.astimezone(IST).date() + timedelta(days=2), time.min, IST).astimezone(timezone.utc)


async def plan_price(session: AsyncSession, tenant_id: uuid.UUID, plan: SubscriptionPlan, billing_period: str) -> tuple[int, int]:
    """(period price, setup fee) for this brand: the list price, or its Custom quote."""
    source = plan
    if plan.code == CUSTOM_PLAN:
        source = await session.scalar(select(CustomPlanTerms).where(CustomPlanTerms.tenant_id == tenant_id))
        if source is None:
            raise ValidationError("This brand has no Custom quote yet.", error_code=BillingErrorCode.PLAN_NOT_FOUND)
    price = source.yearly_price if billing_period == "yearly" else source.monthly_price
    return price, source.setup_fee


async def setup_paid(session: AsyncSession, tenant_id: uuid.UUID, sub: BrandSubscription) -> int:
    """What the brand has paid toward setup fees (before tax).

    Only a Custom build price is charged as a difference (quote): Basic and Pro never ask for a second setup fee.
    A fee paid before the ledger kept it counts as the current plan's fee.
    """
    paid = await session.scalar(
        select(func.coalesce(func.sum(PlanPayment.setup_fee_amount), 0)).where(PlanPayment.tenant_id == tenant_id)
    )
    if paid:
        return int(paid)
    current = await session.get(SubscriptionPlan, sub.plan_id)
    if current is None:
        return 0
    try:
        return (await plan_price(session, tenant_id, current, sub.billing_period))[1]
    except ValidationError:  # a Custom brand without a quote yet
        return 0


async def quote(session: AsyncSession, tenant_id: uuid.UUID, plan_code: str, billing_period: str) -> Quote:
    plan = await plan_by_code(session, plan_code)
    price, setup = await plan_price(session, tenant_id, plan, billing_period)
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id))
    if sub is None or sub.setup_fee_paid_at is None:
        setup_due = setup
    elif plan.code in ("BASIC", "PRO"):
        setup_due = 0  # paid once: moving from Basic to Pro has no setup fee, whatever either plan's fee is now
    else:
        setup_due = max(0, setup - await setup_paid(session, tenant_id, sub))
    percent = (await entitlements.platform_settings(session)).plan_tax_percent
    current = await session.get(SubscriptionPlan, sub.plan_id) if sub else None
    wanted = await extras.next_period(session, tenant_id, from_plan=current.code if current else None, plan_code=plan.code)
    more = await extras.total(session, wanted, billing_period)
    return Quote(plan.code, billing_period, price + more, setup_due, _tax(price + more + setup_due, percent), extras=more)


def receipt_number(paid_at: datetime) -> str:
    return f"ECM-{paid_at:%Y%m%d}-{secrets.token_hex(3).upper()}"


async def record_payment(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    *,
    plan_code: str,
    billing_period: str,
    amount: int,
    paid_at: datetime,
    reference: str,
    provider: str,
    recorded_by: str | None = None,
    note: str | None = None,
    setup_fee_amount: int | None = None,
    period_start: datetime | None = None,
    period_end: datetime | None = None,
    activate: bool = True,
    prepaid: bool = False,
    covered: dict[str, int] | None = None,
) -> PlanPayment:
    """Record money received and (for manual payments) put the brand on the plan it paid for.

    Splits the amount: tax at the platform rate, the setup fee on the first
    payment, the rest is the subscription. Idempotent per (provider, reference).
    Does not commit.

    covered: the extras this payment is for (an automatic payment knows; for one recorded
    by hand, all of them if the amount is enough).

    prepaid: paid before the store went live (the sign-up payment, or a
    payment the team records during setup). The money is recorded (paid_at is
    when it arrived) but the period does not start: the payment waits for
    go-live (awaiting_go_live) and start_prepaid_plan starts it then.
    """
    if amount <= 0:
        raise ValidationError("The amount must be more than zero.")
    if prepaid:
        activate = False
    existing = await session.scalar(
        select(PlanPayment).where(PlanPayment.provider == provider, PlanPayment.reference == reference)
    )
    if existing is not None:
        return _same_payment(existing, tenant_id)
    plan = await plan_by_code(session, plan_code)
    expected = await quote(session, tenant_id, plan.code, billing_period)
    before = await session.scalar(
        select(SubscriptionPlan.code).join(BrandSubscription, BrandSubscription.plan_id == SubscriptionPlan.id).where(BrandSubscription.tenant_id == tenant_id)
    )
    wanted = await extras.next_period(session, tenant_id, from_plan=before, plan_code=plan.code)
    percent = (await entitlements.platform_settings(session)).plan_tax_percent
    tax = _tax_inside(amount, percent)
    setup = expected.setup_fee if setup_fee_amount is None else setup_fee_amount
    setup = min(setup, amount - tax)
    subscription_amount = amount - tax - setup
    if subscription_amount < 0 or setup < 0:
        raise ValidationError("The amounts do not add up.")

    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id).with_for_update())
    if period_start is None:
        extend = (
            sub is not None and sub.plan_id == plan.id and sub.status == SubscriptionStatus.ACTIVE.value
            and sub.billing_period == billing_period and sub.current_period_end > paid_at
            and sub.billing_provider in (OFFLINE, "razorpay")
        )  # fmt: skip
        period_start = sub.current_period_end if extend else paid_at
    period_end = period_end or add_period(period_start, billing_period)

    payment = PlanPayment(
        tenant_id=tenant_id, kind=PaymentKind.PLAN.value, plan_code=plan.code, billing_period=billing_period, period_start=period_start,
        period_end=period_end, amount=amount, subscription_amount=subscription_amount, setup_fee_amount=setup,
        tax_amount=tax, provider=provider, reference=reference[:100], paid_at=paid_at,
        receipt_number=receipt_number(paid_at), recorded_by=recorded_by, note=note, awaiting_go_live=prepaid,
    )  # fmt: skip
    session.add(payment)
    if sub is not None and setup > 0 and sub.setup_fee_paid_at is None:
        sub.setup_fee_paid_at = paid_at
    if prepaid and sub is not None:
        # The plan the client chose, so the store is built (and limited) for it; still in setup.
        sub.plan_id = plan.id
        sub.billing_period = billing_period
    if activate:
        sub = _activate(session, sub, tenant_id, plan, billing_period, period_start, period_end)
        if setup > 0 and sub.setup_fee_paid_at is None:
            sub.setup_fee_paid_at = paid_at
    await session.flush()
    if activate:
        await grant_allowance(session, tenant_id, plan, period_start)
    if not prepaid:
        if covered is None:
            covered = wanted if amount >= expected.total - expected.setup_fee + setup else {}
        await extras.tell_dropped(session, tenant_id, await extras.period_paid(session, tenant_id, period_end, covered), reference)
    from app.lifecycle import service as lifecycle

    if setup > 0:
        await lifecycle.start_setup(session, tenant_id, paid_at)
    if not prepaid:
        await lifecycle.first_payment(session, tenant_id, paid_at)
    from app.notifications.client_notices import payment_received
    from app.partners import earnings as partner_earnings

    # Referral Partner Program (no-op while it is off): in this transaction, so both commit or neither.
    await partner_earnings.on_plan_payment(session, payment)
    await payment_received(session, payment, plan.name)
    return payment


def _activate(
    session: AsyncSession,
    sub: BrandSubscription | None,
    tenant_id: uuid.UUID,
    plan: SubscriptionPlan,
    billing_period: str,
    period_start: datetime,
    period_end: datetime,
) -> BrandSubscription:
    """Put the brand on a plan paid by recorded payments for this period."""
    if sub is None:
        sub = BrandSubscription(
            tenant_id=tenant_id, plan_id=plan.id, status=SubscriptionStatus.ACTIVE.value,
            current_period_start=period_start, current_period_end=period_end, billing_period=billing_period,
        )  # fmt: skip
        session.add(sub)
    sub.plan_id = plan.id
    sub.status = SubscriptionStatus.ACTIVE.value
    sub.billing_period = billing_period
    sub.billing_provider = OFFLINE
    sub.external_subscription_id = None
    sub.provider_event_at = None
    sub.cancel_at_period_end = False
    sub.past_due_since = sub.autopay_halted_at = None
    sub.trial_used = True
    sub.current_period_start, sub.current_period_end = period_start, period_end
    return sub


async def prepaid_payment(session: AsyncSession, tenant_id: uuid.UUID, *, lock: bool = False) -> PlanPayment | None:
    """The first plan payment still waiting for the store to go live (paid at sign-up or during setup), or None."""
    query = (
        select(PlanPayment)
        .where(
            PlanPayment.tenant_id == tenant_id,
            PlanPayment.kind == PaymentKind.PLAN.value,
            PlanPayment.awaiting_go_live.is_(True),
        )
        .order_by(PlanPayment.paid_at, PlanPayment.created_at)
        .limit(1)
    )
    return await session.scalar(query.with_for_update() if lock else query)


async def pre_live(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    """Whether the store has not gone live yet, so a plan payment now must wait for go-live.

    Pre-live: the store's setup record is at REGISTERED, SETUP_FEE_PAID, IN_SETUP,
    REVIEW or FIRST_PAYMENT, with no go-live recorded. Not pre-live once any
    plan period has started, once the team made it live (application or stage),
    and for older stores with no setup record.
    """
    from app.lifecycle import models as lm
    from app.onboarding.models import LIVE as APPLICATION_LIVE, StoreApplication

    started = await session.scalar(
        select(PlanPayment.id).where(
            PlanPayment.tenant_id == tenant_id,
            PlanPayment.kind == PaymentKind.PLAN.value,
            PlanPayment.awaiting_go_live.is_(False),
        ).limit(1)
    )
    if started is not None:
        return False
    application = await session.scalar(select(StoreApplication.status).where(StoreApplication.tenant_id == tenant_id))
    if application == APPLICATION_LIVE:
        return False
    setup = await session.scalar(select(lm.StoreSetup).where(lm.StoreSetup.tenant_id == tenant_id))
    if setup is None:
        return False  # no setup record: an older store, billed as before (period from the payment)
    return (
        setup.stage in (lm.REGISTERED, lm.SETUP_FEE_PAID, lm.IN_SETUP, lm.REVIEW, lm.FIRST_PAYMENT)
        and setup.live_at is None
    )


async def note_not_open_yet(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    """Before a store's sign-up payment: make sure it has a setup record, so its period waits for go-live.

    The record is otherwise made when someone first opens its progress. A store
    already open to shoppers is left alone: its period runs from the payment.
    """
    from app.lifecycle.service import get_setup
    from app.stores.models import Store

    if not await session.scalar(select(Store.published).where(Store.tenant_id == tenant_id)):
        await get_setup(session, tenant_id)


async def waits_for_go_live(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    """Whether a period paid online now starts later, when the store opens to shoppers."""
    from app.stores.models import Store

    published = await session.scalar(select(Store.published).where(Store.tenant_id == tenant_id))
    return not published and await pre_live(session, tenant_id)


async def first_period_paid(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    """Whether any plan payment (not only a setup fee) was ever recorded for this store."""
    paid = await session.scalar(
        select(PlanPayment.id).where(PlanPayment.tenant_id == tenant_id, PlanPayment.kind == PaymentKind.PLAN.value).limit(1)
    )
    return paid is not None


async def start_prepaid_plan(session: AsyncSession, tenant_id: uuid.UUID, at: datetime | None = None) -> PlanPayment | None:
    """Start the periods paid before go-live, from `at` (now): the store leaves setup. Does not commit.

    The first waiting payment runs from `at` for one period; any later one
    follows it. Each payment's period moves to the real one, so receipts and
    reports show it. A no-op (None) when nothing is waiting.
    """
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id).with_for_update())
    waiting = (
        await session.scalars(
            select(PlanPayment)
            .where(
                PlanPayment.tenant_id == tenant_id,
                PlanPayment.kind == PaymentKind.PLAN.value,
                PlanPayment.awaiting_go_live.is_(True),
            )
            .order_by(PlanPayment.paid_at, PlanPayment.created_at)
            .with_for_update()
        )
    ).all()
    if sub is None or not waiting:
        return None
    at = at or datetime.now(timezone.utc)
    start = at
    for payment in waiting:
        payment.period_start, payment.period_end = start, add_period(start, payment.billing_period)
        payment.awaiting_go_live = False
        start = payment.period_end
    first, last = waiting[0], waiting[-1]
    plan = await plan_by_code(session, last.plan_code)
    _activate(session, sub, tenant_id, plan, last.billing_period, first.period_start, last.period_end)
    await extras.went_live(session, tenant_id, last.period_end)
    await session.flush()
    await grant_allowance(session, tenant_id, plan, first.period_start)
    from app.lifecycle import service as lifecycle

    await lifecycle.first_payment(session, tenant_id, at)
    return first


def _same_payment(existing: PlanPayment, tenant_id: uuid.UUID) -> PlanPayment:
    if existing.tenant_id != tenant_id:
        raise ConflictError("That payment reference is already recorded for another brand.")
    return existing


async def record_charge(
    session: AsyncSession,
    tenant_id: uuid.UUID,
    *,
    kind: PaymentKind,
    amount: int,
    paid_at: datetime,
    reference: str,
    provider: str,
    recorded_by: str | None = None,
    note: str | None = None,
    tell: bool = True,
) -> PlanPayment:
    """Record a one-time charge received (setup fee, pack, domain, template). Does not commit.

    tell=False: no receipt email of its own (it was paid together with something that sends one).

    The amount is tax-inclusive at the platform rate. Never a plan payment: it
    extends no plan and carries no subscription amount. Idempotent per
    (provider, reference).
    """
    if kind == PaymentKind.PLAN:
        raise ValueError("Plan payments are recorded with record_payment")
    if amount <= 0:
        raise ValidationError("The amount must be more than zero.")
    existing = await session.scalar(
        select(PlanPayment).where(PlanPayment.provider == provider, PlanPayment.reference == reference)
    )
    if existing is not None:
        return _same_payment(existing, tenant_id)
    percent = (await entitlements.platform_settings(session)).plan_tax_percent
    tax = _tax_inside(amount, percent)
    payment = PlanPayment(
        tenant_id=tenant_id, kind=kind.value, amount=amount, tax_amount=tax,
        setup_fee_amount=amount - tax if kind == PaymentKind.SETUP_FEE else 0,
        charge_amount=0 if kind == PaymentKind.SETUP_FEE else amount - tax,
        provider=provider, reference=reference[:100], paid_at=paid_at, receipt_number=receipt_number(paid_at),
        recorded_by=recorded_by, note=note,
    )  # fmt: skip
    session.add(payment)
    if kind == PaymentKind.SETUP_FEE:
        sub = await session.scalar(
            select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id).with_for_update()
        )
        if sub is not None and sub.setup_fee_paid_at is None:
            sub.setup_fee_paid_at = paid_at
    await session.flush()
    if kind == PaymentKind.SETUP_FEE:
        from app.lifecycle import service as lifecycle

        await lifecycle.start_setup(session, tenant_id, paid_at)
    if tell and kind != PaymentKind.PACK:  # packs send their own receipt (platform_emails.pack_receipt)
        from app.notifications.client_notices import payment_received

        await payment_received(session, payment)
    return payment


async def refunded_so_far(session: AsyncSession, payment: PlanPayment) -> int:
    return int(
        await session.scalar(
            select(func.coalesce(func.sum(PlanRefund.amount), 0)).where(
                PlanRefund.tenant_id == payment.tenant_id, PlanRefund.payment_id == payment.id
            )
        )
        or 0
    )


async def record_refund(
    session: AsyncSession,
    payment_id: uuid.UUID,
    *,
    amount: int,
    reason: str,
    recorded_by: str,
    reference: str | None = None,
    refunded_at: datetime | None = None,
    outside_window: bool = False,
) -> PlanRefund:
    """Refund part or all of a payment's subscription amount. Does not commit."""
    payment = await session.scalar(select(PlanPayment).where(PlanPayment.id == payment_id).with_for_update())
    if payment is None:
        raise NotFoundError("Payment not found")
    if payment.kind != PaymentKind.PLAN.value:
        raise ValidationError(
            "Only plan payments are refunded here. The setup fee is not refundable.",
            details=[{"field": "payment_id", "message": "Not a plan payment"}],
        )
    refunded_at = refunded_at or datetime.now(timezone.utc)
    first = await is_first_plan_payment(session, payment)
    deadline = await refund_deadline(session, payment)
    late = not first or (deadline is not None and refunded_at >= deadline)
    if late and not outside_window:
        why = (
            "The first payment can be refunded only until the end of the day after the store goes live, and that day has passed."
            if first
            else "Only the first month (or year) is refundable."
        )
        raise ValidationError(
            f"{why} Record it anyway only if the platform agreed to an exception.",
            details=[{"field": "outside_window", "message": "Not refundable without an exception"}],
        )
    refundable = payment.subscription_amount - await refunded_so_far(session, payment)
    if amount <= 0 or amount > refundable:
        raise ValidationError(
            f"At most {refundable / 100:.2f} can be refunded: the subscription part, less earlier refunds. "
            "The setup fee is not refundable.",
            details=[{"field": "amount", "message": "More than the refundable amount"}],
        )
    refund = PlanRefund(
        tenant_id=payment.tenant_id, payment_id=payment.id, amount=amount, refunded_at=refunded_at,
        reference=reference, reason=reason[:500], outside_window=late, recorded_by=recorded_by,
    )  # fmt: skip
    session.add(refund)
    await session.flush()
    from app.partners import earnings as partner_earnings

    await partner_earnings.on_refund(session, payment, await refunded_so_far(session, payment), recorded_by)
    return refund


async def history(
    session: AsyncSession, tenant_id: uuid.UUID
) -> list[tuple[PlanPayment, int, datetime | None]]:
    rows = (
        await session.scalars(
            select(PlanPayment).where(PlanPayment.tenant_id == tenant_id).order_by(PlanPayment.paid_at.desc())
        )
    ).all()
    return [(p, await refunded_so_far(session, p), await refund_deadline(session, p)) for p in rows]
