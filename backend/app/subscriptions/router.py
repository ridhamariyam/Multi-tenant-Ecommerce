"""Plan & billing for brands; plan administration for platform operators."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import flags
from app.audit.service import record_platform_action
from app.brands.dependencies import BrandManager
from app.core.config import get_settings
from app.charges import purchases
from app.core.database import get_db
from app.core.error_codes import BrandErrorCode
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.responses import ApiResponse, ok
from app.merchants.dependencies import PlatformAdmin
from app.stores import expiry
from app.subscriptions import billing, changes, choice, entitlements
from app.subscriptions.audit import record_platform_event
from app.subscriptions.constants import (
    BILLING_PERIODS,
    CUSTOM_PLAN,
    FEATURE_DESCRIPTIONS,
    FEATURE_LABELS,
    EXTRA_FEATURES,
    FEATURES,
    NEVER_FEATURES,
    NOT_INCLUDED_FEATURES,
    SUPPORT_WHATSAPP,
    LIMIT_LABELS,
    SOFT_LIMITS,
    PACKS,
    BillingPeriod,
    Limit,
    SubscriptionStatus,
)
from app.subscriptions.models import BrandSubscription, CustomPlanTerms, SubscriptionPlan
from app.subscriptions.service import (
    SubscriptionService,
    ensure_default_plans,
    in_setup,
    lapsed,
    never_paid,
    plan_by_code,
)
from app.tenants.models import Tenant
from app.tenants.resolver import CurrentTenant

router = APIRouter(tags=["Billing"])

MAX_PRICE = 100_000_000  # ₹10 lakh in paise


class PlanRead(BaseModel):
    code: str
    name: str
    monthly_price: int  # paise, final unless the platform adds plan tax
    yearly_price: int
    setup_fee: int  # once, with the first payment
    currency: str
    product_limit: int | None
    photo_limit: int | None = None  # photos per product
    staff_limit: int | None
    monthly_message_quota: int
    monthly_ai_images: int
    monthly_order_limit: int | None = None  # soft: going over it never refuses an order
    features: dict[str, bool]
    is_active: bool
    is_public: bool


class FeatureRead(BaseModel):
    key: str
    label: str
    description: str
    # "plan": part of Basic/Pro; "extra": outside the plans, switched on per Custom client.
    group: str = "plan"


class LimitUsage(BaseModel):
    key: str
    label: str
    used: int
    limit: int | None  # None = unlimited
    soft: bool = False  # never enforced; going over shows an upgrade banner


class OrderLimitNotice(BaseModel):
    """The brand took more orders this month than its plan includes (orders were all accepted)."""

    used: int
    limit: int
    plan_name: str | None
    upgrade_plan: str | None
    upgrade_plan_name: str | None


class SubscriptionRead(BaseModel):
    status: str
    billing_provider: str
    billing_period: str
    current_period_start: datetime
    current_period_end: datetime
    cancel_at_period_end: bool
    trial_used: bool
    lapsed: bool
    setup_fee_paid: bool


class PackRead(BaseModel):
    code: str
    label: str
    kind: str  # message | ai_image
    credits: int
    price: int  # paise, final


class PaymentRead(BaseModel):
    id: UUID
    kind: str  # plan | setup_fee | pack | domain_service
    receipt_number: str
    # Plan payments only.
    plan_code: str | None
    billing_period: str | None
    period_start: datetime | None
    period_end: datetime | None
    amount: int
    subscription_amount: int
    setup_fee_amount: int
    charge_amount: int
    tax_amount: int
    refunded: int
    provider: str
    reference: str
    paid_at: datetime
    # Plan payments only: the subscription part is refundable until then.
    refundable_until: datetime | None
    # Paid before go-live: the period above is a placeholder until the store goes live.
    awaiting_go_live: bool = False


class NextPaymentRead(BaseModel):
    plan_code: str
    billing_period: str
    subscription_amount: int
    setup_fee: int  # only on the first payment
    tax: int
    total: int
    due_at: datetime | None


class PaymentDueRead(BaseModel):
    """A payment to make now: first | soon | late | autopay_failed | autopay_stopped."""

    kind: str
    due_at: datetime | None = None
    pauses_at: datetime | None = None
    # Marked "never pause automatically": the message must not suggest the store will close.
    never_pauses: bool = False


class PlanChoiceRead(BaseModel):
    """Nothing paid yet: the plan chosen at sign-up, and what each plan and period would charge today."""

    plan_code: str
    billing_period: str
    options: list[NextPaymentRead]


class ExtraRead(BaseModel):
    key: str
    name: str
    text: str
    most: int
    quantity: int  # now
    next_quantity: int  # from the next payment
    paid_until: datetime | None
    # False: no longer sold on this plan, but this store has it until it ends.
    offered: bool


class ExtrasRead(BaseModel):
    """Extras on the plan's bill. None while they are switched off."""

    items: list[ExtraRead]
    price: int  # each, per billing period
    basic_limit: bool  # Basic: one extra at most


class BillingRead(BaseModel):
    plan: PlanRead | None
    # What actually applies (a Custom brand's own terms, trial quotas at zero).
    effective_plan: PlanRead | None
    subscription: SubscriptionRead | None
    # The storefront is closed to the public until the brand pays.
    paused: bool
    # Billed by hand, setup fee paid, first month due after the client's review:
    # being built, not on a free trial (no trial dates are sent).
    in_setup: bool = False
    # Registered, nothing paid: the dashboard is open, the store private, no deadline.
    not_paid_yet: bool = False
    # The platform's demo store: no billing, no limits, never paused.
    exempt: bool = False
    # Basic terms (none of Pro's tools): the console shows the simple menu and
    # Pro's screens as locked ("Available on Pro").
    is_basic: bool = False
    # The features this store has now (plan, then per-store switches, minus
    # anything not offered): what the console unlocks.
    enabled_features: list[str] = []
    # The Ecommee support WhatsApp number (digits, with country code).
    support_whatsapp: str = ""
    # When the team paused the store by hand (missed payment), and why.
    paused_by_team: bool = False
    trial_ends_at: datetime | None
    trial_days_left: int | None
    tax_percent: Decimal
    usage: dict[str, int]
    limits: list[LimitUsage]
    features: list[FeatureRead]
    plans: list[PlanRead]
    online_billing: bool
    # Prepaid packs on sale, and unused pack credits by kind (they never expire).
    packs: list[PackRead]
    pack_credits: dict[str, int]
    payments: list[PaymentRead]
    # What the next charge will be at the list price (None for internal plans).
    next_payment: NextPaymentRead | None
    # Before the first payment: the client's chosen plan (next_payment is for it). None once paid.
    plan_choice: PlanChoiceRead | None = None
    # The first charge of moving up to Pro (the plan and tax; no setup fee), shown before confirming.
    upgrade: NextPaymentRead | None = None
    # A template level or an own domain, bought once (app.charges.purchases). None while switched off.
    once: dict[str, Any] | None = None
    # Own domains running out within 30 days, or run out: {"title", "text"} (app.stores.expiry).
    domain_notices: list[dict[str, str]] = []
    # Off: a Basic merchant asks the team on WhatsApp instead of paying for Pro here.
    self_upgrade: bool = False
    # False while the store is in setup (before the client's review): nothing can be paid yet.
    checkout_open: bool = True
    # Paid at sign-up with the setup fee; starts when the store goes live.
    first_month_prepaid: bool = False
    # When the next payment for the current plan opens (None: it can be paid now, or nothing is paid ahead).
    payment_opens_at: datetime | None = None
    payment_due: PaymentDueRead | None = None
    order_limit: OrderLimitNotice | None = None
    extras: ExtrasRead | None = None


class CheckoutCreate(BaseModel):
    plan_code: str = Field(min_length=2, max_length=30)
    billing_period: str = Field(default="monthly", pattern="^(monthly|yearly)$")


class PlanChoiceWrite(BaseModel):
    plan_code: str = Field(min_length=2, max_length=30)
    billing_period: str = Field(default="monthly", pattern="^(monthly|yearly)$")


class CheckoutConfirm(BaseModel):
    razorpay_payment_id: str = Field(min_length=4, max_length=64)
    razorpay_subscription_id: str = Field(min_length=4, max_length=64)
    razorpay_signature: str = Field(min_length=16, max_length=200)


def plan_read(plan: SubscriptionPlan | CustomPlanTerms | None, *, base: SubscriptionPlan | None = None) -> PlanRead | None:
    """A plan row, or a Custom brand's terms shown under the Custom plan's name."""
    if plan is None:
        return None
    meta = base or plan
    return PlanRead(
        code=meta.code, name=meta.name, monthly_price=plan.monthly_price, yearly_price=plan.yearly_price,
        setup_fee=plan.setup_fee, currency=getattr(meta, "currency", "INR"), product_limit=plan.product_limit,
        photo_limit=getattr(plan, "photo_limit", None),
        staff_limit=plan.staff_limit,
        monthly_message_quota=plan.monthly_message_quota, monthly_ai_images=plan.monthly_ai_images,
        monthly_order_limit=plan.monthly_order_limit,
        features={f: bool((plan.features or {}).get(f)) for f in FEATURES},
        is_active=meta.is_active, is_public=meta.is_public,
    )  # fmt: skip


def _effective_read(ent: entitlements.Entitlements, plan: SubscriptionPlan | None) -> PlanRead | None:
    if plan is None or ent.unrestricted:
        return None
    return PlanRead(
        code=plan.code, name=plan.name, monthly_price=ent.monthly_price, yearly_price=ent.yearly_price,
        setup_fee=ent.setup_fee, currency=plan.currency,
        product_limit=ent.limit(Limit.PRODUCTS), photo_limit=ent.limit(Limit.PHOTOS), staff_limit=ent.limit(Limit.STAFF),
        monthly_message_quota=ent.limit(Limit.MESSAGES) or 0, monthly_ai_images=ent.limit(Limit.AI_IMAGES) or 0,
        monthly_order_limit=ent.limit(Limit.ORDERS),
        features={f: ent.has(f) for f in FEATURES}, is_active=plan.is_active, is_public=plan.is_public,
    )  # fmt: skip


def features_catalogue() -> list[FeatureRead]:
    """The plan features shown in plan tables and the Custom terms editor.

    "Not included right now" features and features never offered are left out
    entirely; extras are marked so plan tables can skip them.
    """
    hidden = flags.disabled_features() | {f.value for f in NOT_INCLUDED_FEATURES | NEVER_FEATURES}
    extras = {f.value for f in EXTRA_FEATURES}
    return [
        FeatureRead(
            key=f, label=FEATURE_LABELS[f], description=FEATURE_DESCRIPTIONS[f], group="extra" if f in extras else "plan"
        )
        for f in FEATURES
        if f not in hidden
    ]


async def _billing_read(session: AsyncSession, tenant_id: UUID) -> BillingRead:
    data = await billing.overview(session, tenant_id)
    sub = data["subscription"]
    ent = await entitlements.get_entitlements(session, tenant_id)
    used = await entitlements.usage(session, tenant_id)
    settings = await entitlements.platform_settings(session)
    from app.subscriptions.metering import pack_credits_left

    pack_credits = await pack_credits_left(session, tenant_id)
    # The old message allowance and packs: only for a store that has some. New messages use the WhatsApp wallet.
    old_messages = bool(ent.limit(Limit.MESSAGES) != 0 or pack_credits.get("message"))
    from app.subscriptions.payments import history, quote

    paid = await history(session, tenant_id)
    plan_row = data["plan"]
    next_payment = plan_choice = None
    chosen = await choice.current(session, sub, plan_row)
    if chosen is not None:
        picked, on_sale = chosen
        options = []
        for code in on_sale:
            for period in choice.PERIODS:
                o = await quote(session, tenant_id, code, period)
                options.append(NextPaymentRead(
                    plan_code=o.plan_code, billing_period=o.billing_period, subscription_amount=o.subscription_amount,
                    setup_fee=o.setup_fee, tax=o.tax, total=o.total, due_at=None,
                ))  # fmt: skip
        plan_choice = PlanChoiceRead(plan_code=picked.plan_code, billing_period=picked.billing_period, options=options)
    if sub is not None and plan_row is not None and plan_row.code not in ("PLATFORM",):
        due_plan, due_period = (chosen[0].plan_code, chosen[0].billing_period) if chosen else (plan_row.code, sub.billing_period)
        try:
            q = await quote(session, tenant_id, due_plan, due_period)
            next_payment = NextPaymentRead(
                plan_code=q.plan_code, billing_period=q.billing_period, subscription_amount=q.subscription_amount,
                setup_fee=q.setup_fee, tax=q.tax, total=q.total, due_at=None if never_paid(sub) else sub.current_period_end,
            )  # fmt: skip
        except (ValidationError, NotFoundError):  # a Custom brand without a quote yet
            next_payment = None
    upgrade = None
    if sub is not None and plan_row is not None and plan_row.code == "BASIC":
        try:
            u = await quote(session, tenant_id, "PRO", sub.billing_period)
            upgrade = NextPaymentRead(
                plan_code=u.plan_code, billing_period=u.billing_period, subscription_amount=u.subscription_amount,
                setup_fee=u.setup_fee, tax=u.tax, total=u.total, due_at=None,
            )  # fmt: skip
        except (ValidationError, NotFoundError):
            upgrade = None
    now = datetime.now(timezone.utc)
    setting_up, unpaid = in_setup(sub), never_paid(sub)
    trialing = sub is not None and sub.status == SubscriptionStatus.TRIALING.value and not setting_up and not unpaid
    trial_end = sub.current_period_end if trialing else None
    from app.subscriptions.order_limit import notice as order_limit_notice

    over = await order_limit_notice(session, tenant_id)
    open_for_checkout = await billing.checkout_open(session, tenant_id, sub)
    from app.subscriptions.payments import prepaid_payment

    prepaid = await prepaid_payment(session, tenant_id) is not None
    from app.subscriptions.due import payment_due
    from app.subscriptions.entitlements import gst_allowed
    from app.subscriptions.extras import GST_INVOICES

    owed = None if plan_row is not None and plan_row.code == "PLATFORM" else await payment_due(session, tenant_id, sub, now)
    await session.commit()
    return BillingRead(
        paused=bool(sub) and lapsed(sub),
        in_setup=setting_up,
        not_paid_yet=unpaid,
        first_month_prepaid=prepaid,
        payment_opens_at=billing.payment_opens_at(sub),
        payment_due=PaymentDueRead(kind=owed.kind, due_at=owed.due_at, pauses_at=owed.pauses_at, never_pauses=sub.never_auto_pause) if owed else None,
        exempt=bool(sub and sub.billing_exempt),
        is_basic=not ent.unrestricted and ent.plan_code is not None and ent.basic_terms,
        enabled_features=sorted({*ent.features, *([GST_INVOICES] if await gst_allowed(session, tenant_id) else [])}),
        support_whatsapp=SUPPORT_WHATSAPP,
        paused_by_team=bool(sub and sub.paused_at),
        trial_ends_at=trial_end,
        trial_days_left=max(0, math.ceil((trial_end - now).total_seconds() / 86400)) if trial_end else None,
        tax_percent=settings.plan_tax_percent,
        plan=plan_read(data["plan"]),
        effective_plan=_effective_read(ent, data["plan"]),
        subscription=SubscriptionRead(
            status=sub.status, billing_provider=sub.billing_provider, billing_period=sub.billing_period,
            current_period_start=sub.current_period_start, current_period_end=sub.current_period_end,
            cancel_at_period_end=sub.cancel_at_period_end, trial_used=sub.trial_used, lapsed=lapsed(sub),
            setup_fee_paid=sub.setup_fee_paid_at is not None,
        ) if sub else None,  # fmt: skip
        usage=used,
        limits=[
            LimitUsage(key=l.value, label=LIMIT_LABELS[l.value], used=used[l.value], limit=ent.limit(l), soft=l in SOFT_LIMITS)
            for l in Limit
            if l.value not in flags.disabled_limits() and (l is not Limit.MESSAGES or old_messages)
        ],
        features=features_catalogue(),
        plans=[plan_read(p) for p in data["plans"]],
        online_billing=data["online_billing"],
        packs=[
            PackRead(code=c, label=p["label"], kind=p["kind"], credits=p["credits"], price=p["price"])
            for c, p in PACKS.items()
            if p["kind"] not in flags.disabled_pack_kinds() and (p["kind"] != "message" or old_messages)
        ],
        pack_credits={"message": pack_credits.get("message", 0), "ai_image": pack_credits.get("ai_image", 0)},
        payments=[_payment_read(p, refunded, deadline) for p, refunded, deadline in paid],
        next_payment=next_payment,
        plan_choice=plan_choice,
        upgrade=upgrade,
        self_upgrade=get_settings().merchant_self_upgrade,
        checkout_open=open_for_checkout,
        order_limit=OrderLimitNotice(**over) if over else None,
        extras=await _extras_read(session, tenant_id, sub, plan_row),
        once=await purchases.offers(session, tenant_id) if sub is not None and not sub.billing_exempt else None,
        domain_notices=await expiry.notices(session, tenant_id),
    )


async def _extras_read(session: AsyncSession, tenant_id: UUID, sub, plan) -> ExtrasRead | None:
    from app.subscriptions import extras

    if sub is None or plan is None or sub.billing_exempt or plan.code == "PLATFORM" or not flags.enabled(flags.PlatformFlag.PAID_EXTRAS):
        return None
    have = {k: a for k, a in (await extras.rows(session, tenant_id)).items() if extras.running(a)}
    sold = extras.offered(plan.code)
    items = []
    for key, extra in extras.EXTRAS.items():
        row = have.get(key)
        if key not in sold and row is None:
            continue
        now_have = row.quantity if row else 0
        items.append(ExtraRead(
            key=key, name=extra.name, text=extra.text, most=extra.most, quantity=now_have, offered=key in sold,
            next_quantity=now_have if row is None or row.next_quantity is None else row.next_quantity, paid_until=row.paid_until if row else None,
        ))  # fmt: skip
    return ExtrasRead(items=items, price=await extras.price(session, sub.billing_period), basic_limit=plan.code == "BASIC")


def _payment_read(p, refunded: int, refundable_until: datetime | None) -> PaymentRead:
    return PaymentRead(
        id=p.id, kind=p.kind, receipt_number=p.receipt_number, plan_code=p.plan_code, billing_period=p.billing_period,
        period_start=p.period_start, period_end=p.period_end, amount=p.amount,
        subscription_amount=p.subscription_amount, setup_fee_amount=p.setup_fee_amount,
        charge_amount=p.charge_amount, tax_amount=p.tax_amount,
        refunded=refunded, provider=p.provider, reference=p.reference, paid_at=p.paid_at,
        refundable_until=refundable_until, awaiting_go_live=bool(getattr(p, "awaiting_go_live", False)),
    )  # fmt: skip


@router.get("/plans", response_model=ApiResponse[list[PlanRead]], summary="The public price list")
async def price_list(session: AsyncSession = Depends(get_db)):
    """The plans on sale (Basic and Pro). Custom is quoted per brand and never listed."""
    return ok([plan_read(p) for p in await entitlements.public_plans(session)], message="Plans")


@router.get("/plans/custom", response_model=ApiResponse[PlanRead], summary="Custom's starting prices (quoted per client)")
async def custom_starting_prices(session: AsyncSession = Depends(get_db)):
    """What the website shows as "from": Custom is quoted per client, so it is not on the price list."""
    from app.subscriptions.service import ensure_default_plans

    await ensure_default_plans(session)
    return ok(plan_read(await plan_by_code(session, CUSTOM_PLAN)), message="Custom starting prices")


@router.get("/plans/offers", response_model=ApiResponse[dict], summary="Custom sizes and add-ons, as far as they are on sale")
async def site_offers(session: AsyncSession = Depends(get_db)):
    from app.client_links.prices import on_the_site

    out = await on_the_site(session)
    await session.commit()
    return ok(out, message="Offers")



@router.get("/brand/billing", response_model=ApiResponse[BillingRead], summary="This brand's plan, usage and plans")
async def get_billing(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    return ok(await _billing_read(session, tenant.id), message="Billing")


class ReferralRead(BaseModel):
    brand_name: str
    status: str  # signed_up | earned | given
    signed_up_at: datetime
    given_at: datetime | None
    given_how: str | None


class ReferralsRead(BaseModel):
    code: str
    link: str
    free_months: int
    referrals: list[ReferralRead]


@router.get(
    "/brand/referrals",
    response_model=ApiResponse[ReferralsRead],
    summary="This brand's referral link and rewards",
    dependencies=[flags.flag_required(flags.PlatformFlag.REFERRALS)],
)
async def get_referrals(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    from app.core.config import get_settings
    from app.stores.models import Store
    from app.subscriptions.referrals import summary

    code = await session.scalar(select(Store.subdomain).where(Store.tenant_id == tenant.id).order_by(Store.created_at).limit(1))
    rows = await summary(session, tenant.id)
    return ok(
        ReferralsRead(
            code=code or "",
            link=f"{get_settings().console_base_url}/register?ref={code}" if code else "",
            free_months=sum(1 for r, _ in rows if r.status == "given"),
            referrals=[
                ReferralRead(brand_name=name, status=r.status, signed_up_at=r.created_at, given_at=r.given_at, given_how=r.given_how)
                for r, name in rows
            ],
        ),
        message="Referrals",
    )


@router.put("/brand/billing/plan-choice", response_model=ApiResponse[BillingRead], summary="Choose Basic or Pro before the first payment")
async def choose_plan(data: PlanChoiceWrite, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    await choice.choose(session, tenant.id, data.plan_code.upper(), data.billing_period)
    return ok(await _billing_read(session, tenant.id), message="Plan chosen")


@router.post("/brand/billing/checkout", response_model=ApiResponse[dict[str, Any]], summary="Start paying for a plan")
async def checkout(data: CheckoutCreate, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    return ok(await billing.start_checkout(session, tenant, data.plan_code, data.billing_period), message="Checkout ready")


class ChangeRequest(BaseModel):
    """Move to Pro, or have exactly these extras. There is no price field: the server works it out."""

    model_config = {"extra": "forbid"}

    upgrade: Literal["monthly", "yearly"] | None = None
    extras: dict[str, int] | None = Field(default=None, max_length=10)


class ChangeStart(ChangeRequest):
    # The amounts the client was shown: if they no longer match, nothing starts.
    pay_now: int
    recurring: int


class ChangeLine(BaseModel):
    label: str
    amount: int


class ChangeRead(BaseModel):
    kind: str
    plan_name: str
    billing_period: str
    lines: list[ChangeLine]
    credit: int
    tax: int
    pay_now: int
    recurring: int
    next_at: datetime
    needs_approval: bool


class ChangeResult(BaseModel):
    checkout: dict[str, Any] | None  # None: saved, nothing to approve
    billing: BillingRead | None


async def _change(session: AsyncSession, tenant_id: UUID, data: ChangeRequest, *, lock: bool = False) -> changes.Change:
    if (data.upgrade is None) == (data.extras is None):
        raise ValidationError("Choose one change.")
    if data.upgrade is not None:
        return await changes.upgrade(session, tenant_id, data.upgrade, lock=lock)
    return await changes.change_extras(session, tenant_id, data.extras, lock=lock)


@router.post("/brand/billing/change/preview", response_model=ApiResponse[ChangeRead], summary="What a change costs today and after that")
async def preview_change(data: ChangeRequest, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    c = await _change(session, tenant.id, data)
    read = ChangeRead(**{k: v for k, v in c.__dict__.items() if k in ChangeRead.model_fields and k != "lines"}, lines=[ChangeLine(label=a, amount=b) for a, b in c.lines])
    await session.commit()
    return ok(read, message="Preview")


@router.post("/brand/billing/change", response_model=ApiResponse[ChangeResult], summary="Start a change: the new automatic payment to approve")
async def start_change(data: ChangeStart, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    c = await _change(session, tenant.id, data, lock=True)
    if (c.pay_now, c.recurring) != (data.pay_now, data.recurring):
        raise ConflictError("The amount has changed since you opened this. Please check it again.")
    started = await changes.start(session, tenant, c)
    return ok(ChangeResult(checkout=started, billing=None if started else await _billing_read(session, tenant.id)), message="Ready" if started else "Saved")


@router.post("/brand/billing/confirm", response_model=ApiResponse[BillingRead], summary="Confirm an authorised subscription")
async def confirm(data: CheckoutConfirm, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    await billing.confirm_checkout(
        session, tenant.id, payment_id=data.razorpay_payment_id,
        subscription_id=data.razorpay_subscription_id, signature=data.razorpay_signature,
    )  # fmt: skip
    return ok(await _billing_read(session, tenant.id), message="Plan updated")


@router.post("/brand/billing/cancel", response_model=ApiResponse[BillingRead], summary="Stop renewing the paid plan")
async def cancel(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    await billing.cancel(session, tenant.id)
    return ok(await _billing_read(session, tenant.id), message="Subscription cancelled")


@router.post("/brand/billing/resume", response_model=ApiResponse[BillingRead], summary="Undo a cancel before the plan ends")
async def resume(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    await billing.resume(session, tenant.id)
    return ok(await _billing_read(session, tenant.id), message="Plan kept")


@router.get("/brand/billing/payments/{payment_id}/receipt", summary="A plan payment's receipt (PDF)")
async def payment_receipt(payment_id: UUID, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    from fastapi.responses import Response

    from app.subscriptions.models import PlanPayment, PlanRefund
    from app.subscriptions.receipts import build_receipt

    payment = await session.scalar(select(PlanPayment).where(PlanPayment.tenant_id == tenant.id, PlanPayment.id == payment_id))
    if payment is None:
        raise NotFoundError("Payment not found")
    plan = (
        await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == payment.plan_code))
        if payment.plan_code
        else None
    )
    refunds = (
        await session.scalars(select(PlanRefund).where(PlanRefund.tenant_id == tenant.id, PlanRefund.payment_id == payment.id).order_by(PlanRefund.refunded_at))
    ).all()
    pdf = build_receipt(payment, tenant.name, plan.name if plan else payment.plan_code, [(f"{r.refunded_at:%d %b %Y}", r.amount) for r in refunds])
    return Response(
        content=pdf, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="receipt-{payment.receipt_number}.pdf"', "Cache-Control": "private, no-store"},
    )  # fmt: skip


class PackConfirm(BaseModel):
    razorpay_order_id: str = Field(min_length=4, max_length=64)
    razorpay_payment_id: str = Field(min_length=4, max_length=64)
    razorpay_signature: str = Field(min_length=16, max_length=200)


@router.post("/brand/billing/packs/{code}/checkout", response_model=ApiResponse[dict[str, Any]], summary="Start buying a prepaid pack")
async def pack_checkout(code: str, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    from app.subscriptions import packs

    return ok(await packs.start_checkout(session, tenant, code), message="Checkout ready")


@router.post("/brand/billing/packs/confirm", response_model=ApiResponse[BillingRead], summary="Confirm a paid pack")
async def pack_confirm(data: PackConfirm, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    from app.subscriptions import packs

    await packs.confirm_checkout(
        session, tenant.id, order_id=data.razorpay_order_id, payment_id=data.razorpay_payment_id, signature=data.razorpay_signature
    )
    return ok(await _billing_read(session, tenant.id), message="Pack added")


class SetupFeeStart(BaseModel):
    plan_code: str = Field(min_length=2, max_length=30)
    billing_period: str = Field(default="monthly", pattern="^(monthly|yearly)$")


@router.post("/brand/billing/setup-fee/checkout", response_model=ApiResponse[dict[str, Any]], summary="Start the sign-up payment: setup fee + first month (or year)")
async def setup_fee_checkout(data: SetupFeeStart, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    from app.subscriptions import setup_fee

    return ok(await setup_fee.start_checkout(session, tenant, data.plan_code, data.billing_period), message="Checkout ready")


@router.post("/brand/billing/setup-fee/confirm", response_model=ApiResponse[BillingRead], summary="Confirm a paid setup fee")
async def setup_fee_confirm(data: PackConfirm, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    from app.subscriptions import setup_fee

    await setup_fee.confirm_checkout(
        session, tenant.id, order_id=data.razorpay_order_id, payment_id=data.razorpay_payment_id, signature=data.razorpay_signature
    )
    return ok(await _billing_read(session, tenant.id), message="Setup fee paid")


@router.post("/billing/razorpay/webhook", response_model=ApiResponse[dict[str, str]], summary="Razorpay subscription events")
async def webhook(
    request: Request,
    signature: str | None = Header(default=None, alias="X-Razorpay-Signature"),
    event_id: str | None = Header(default=None, alias="X-Razorpay-Event-Id"),
    session: AsyncSession = Depends(get_db),
):
    result = await billing.handle_webhook(session, await request.body(), signature, event_id)
    return ok({"result": result}, message="Webhook received")


# ------------------------------------------------------------ platform operators


class Terms(BaseModel):
    """Prices (paise), limits (None = unlimited) and features: a plan's or a Custom brand's."""

    monthly_price: int = Field(ge=0, le=MAX_PRICE)
    yearly_price: int = Field(ge=0, le=MAX_PRICE)
    setup_fee: int = Field(ge=0, le=MAX_PRICE)
    product_limit: int | None = Field(default=None, ge=0, le=10_000_000)
    photo_limit: int | None = Field(default=None, ge=1, le=100)
    staff_limit: int | None = Field(default=None, ge=1, le=10_000)
    monthly_message_quota: int = Field(ge=0, le=10_000_000)
    monthly_ai_images: int = Field(ge=0, le=1_000_000)
    monthly_order_limit: int | None = Field(default=None, ge=1, le=10_000_000)
    features: dict[str, bool]

    @field_validator("features")
    @classmethod
    def _known(cls, value: dict[str, bool]) -> dict[str, bool]:
        unknown = set(value) - set(FEATURES)
        if unknown:
            raise ValueError(f"Unknown features: {', '.join(sorted(unknown))}")
        # Never offered / not included right now: off on every plan and quote.
        off = {f.value for f in NEVER_FEATURES | NOT_INCLUDED_FEATURES}
        return {f: bool(value.get(f)) and f not in off for f in FEATURES}


class PlanUpdate(Terms):
    name: str = Field(min_length=1, max_length=100)
    is_active: bool
    is_public: bool


class CustomTermsWrite(Terms):
    note: str | None = Field(default=None, max_length=2000)


class AssignPlan(BaseModel):
    plan_code: str = Field(min_length=2, max_length=30)
    billing_period: str = Field(default=BillingPeriod.MONTHLY.value)

    @field_validator("billing_period")
    @classmethod
    def _period(cls, value: str) -> str:
        if value not in BILLING_PERIODS:
            raise ValueError("billing_period must be monthly or yearly")
        return value


class PlatformSettingsRead(BaseModel):
    trial_days: int
    plan_tax_percent: Decimal
    # Salesperson commission per client payment (paise), first 12 months.
    default_commission: int = 15000


class PlatformSettingsWrite(BaseModel):
    # There is no free trial any more; still accepted from older dashboards.
    trial_days: int | None = Field(default=None, ge=1, le=90)
    plan_tax_percent: Decimal = Field(ge=0, le=28, decimal_places=2)
    default_commission: int | None = Field(default=None, ge=0, le=10_000_000)


TERM_FIELDS = (
    "monthly_price", "yearly_price", "setup_fee", "product_limit", "photo_limit", "staff_limit",
    "monthly_message_quota", "monthly_ai_images", "monthly_order_limit", "features",
)  # fmt: skip


def _diff(row: Any, data: dict[str, Any]) -> dict[str, Any]:
    return {k: {"from": getattr(row, k, None), "to": v} for k, v in data.items() if getattr(row, k, None) != v}


async def _tenant(session: AsyncSession, brand_id: UUID) -> Tenant:
    tenant = await session.get(Tenant, brand_id)
    if tenant is None:
        raise NotFoundError("Brand not found", error_code=BrandErrorCode.NOT_FOUND)
    return tenant


@router.get("/platform/admin/plans", response_model=ApiResponse[list[PlanRead]], summary="Every plan")
async def list_plans(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    await ensure_default_plans(session)
    plans = (await session.scalars(select(SubscriptionPlan).order_by(SubscriptionPlan.sort_order))).all()
    return ok([plan_read(p) for p in plans], message="Plans")


@router.get("/platform/admin/features", response_model=ApiResponse[list[FeatureRead]], summary="Every plan feature")
async def list_features(admin: PlatformAdmin):
    return ok(features_catalogue(), message="Features")


@router.put("/platform/admin/plans/{code}", response_model=ApiResponse[PlanRead], summary="Edit a plan")
async def update_plan(
    code: str, data: PlanUpdate, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)
):
    plan = await plan_by_code(session, code)
    if plan.code == CUSTOM_PLAN and data.is_public:
        raise ValidationError("The Custom plan is quoted per brand and is never on the public price list.")
    values = data.model_dump()
    changes = _diff(plan, values)
    # Razorpay plans have a fixed amount: the next checkout at a changed price creates a new one.
    if "monthly_price" in changes:
        plan.razorpay_plan_id = None
    if "yearly_price" in changes:
        plan.razorpay_yearly_plan_id = None
    for key, value in values.items():
        setattr(plan, key, value)
    await record_platform_event(
        session, admin.email, "plan.updated", "plan", plan.code, f"Plan {plan.name} edited", changes, request=request
    )
    await session.commit()
    return ok(plan_read(plan), message="Plan saved")


@router.put("/platform/admin/brands/{brand_id}/plan", response_model=ApiResponse[PlanRead], summary="Put a brand on a plan by hand")
async def assign_plan(
    brand_id: UUID, data: AssignPlan, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)
):
    await _tenant(session, brand_id)
    plan = await plan_by_code(session, data.plan_code)
    await SubscriptionService(session, brand_id).change_plan(plan.code, SubscriptionStatus.ACTIVE, data.billing_period)
    summary = f"Plan set to {plan.name} ({data.billing_period}) by the platform team"
    await record_platform_action(session, brand_id, admin.email, "plan.assigned", "subscription", brand_id, summary=summary, request=request)
    await record_platform_event(
        session, admin.email, "plan.assigned", "brand", str(brand_id), summary,
        {"plan": plan.code, "billing_period": data.billing_period}, tenant_id=brand_id, request=request,
    )  # fmt: skip
    await session.commit()
    return ok(plan_read(plan), message="Plan assigned")


@router.get(
    "/platform/admin/brands/{brand_id}/custom-terms",
    response_model=ApiResponse[PlanRead | None],
    summary="A brand's Custom plan quote",
)
async def get_custom_terms(brand_id: UUID, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    await _tenant(session, brand_id)
    terms = await session.scalar(select(CustomPlanTerms).where(CustomPlanTerms.tenant_id == brand_id))
    base = await plan_by_code(session, CUSTOM_PLAN)
    return ok(plan_read(terms, base=base) if terms else None, message="Custom terms")


@router.put(
    "/platform/admin/brands/{brand_id}/custom-terms",
    response_model=ApiResponse[PlanRead],
    summary="Set a brand's Custom plan prices, limits and features",
)
async def put_custom_terms(
    brand_id: UUID, data: CustomTermsWrite, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)
):
    tenant = await _tenant(session, brand_id)
    values = data.model_dump()
    terms = await session.scalar(select(CustomPlanTerms).where(CustomPlanTerms.tenant_id == brand_id))
    changes = _diff(terms, values) if terms else {k: {"from": None, "to": v} for k, v in values.items()}
    if terms is None:
        terms = CustomPlanTerms(tenant_id=brand_id, **values)
        session.add(terms)
    else:
        for key, value in values.items():
            setattr(terms, key, value)
    terms.updated_by = admin.email
    await session.flush()
    # A lower lookbook cap applies at once (data is kept, extra looks are hidden).
    summary = f"Custom plan terms for {tenant.name} changed"
    await record_platform_action(session, brand_id, admin.email, "plan.custom_terms", "subscription", brand_id, summary=summary, request=request)
    await record_platform_event(
        session, admin.email, "plan.custom_terms", "brand", str(brand_id), summary, changes, tenant_id=brand_id, request=request
    )
    await session.commit()
    return ok(plan_read(terms, base=await plan_by_code(session, CUSTOM_PLAN)), message="Custom terms saved")


@router.get("/platform/admin/settings", response_model=ApiResponse[PlatformSettingsRead], summary="Plan tax and default commission")
async def get_platform_settings(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    row = await entitlements.platform_settings(session)
    await session.commit()
    return ok(PlatformSettingsRead(trial_days=row.trial_days, plan_tax_percent=row.plan_tax_percent, default_commission=row.default_commission), message="Settings")


@router.put("/platform/admin/settings", response_model=ApiResponse[PlatformSettingsRead], summary="Change the plan tax and default commission")
async def put_platform_settings(
    data: PlatformSettingsWrite, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)
):
    row = await entitlements.platform_settings(session)
    changes = _diff(row, data.model_dump(exclude_none=True))
    row.plan_tax_percent, row.updated_by = data.plan_tax_percent, admin.email
    if data.trial_days is not None:
        row.trial_days = data.trial_days
    if data.default_commission is not None:
        row.default_commission = data.default_commission
    await record_platform_event(session, admin.email, "settings.updated", "settings", "1", "Platform settings changed", changes, request=request)
    await session.commit()
    return ok(
        PlatformSettingsRead(trial_days=row.trial_days, plan_tax_percent=row.plan_tax_percent, default_commission=row.default_commission),
        message="Settings saved",
    )



class BrandUsageRead(BaseModel):
    brand_id: UUID
    brand_name: str
    plan: str | None
    status: str | None
    # Plain words for the team: "exempt", "in setup", "paused", "not paid yet" or None.
    stage: str | None = None
    period: str
    messages_used: int
    messages_allowance: int | None
    ai_images_used: int
    ai_images_allowance: int | None
    message_pack_credits: int
    ai_image_pack_credits: int


@router.get("/platform/admin/usage", response_model=ApiResponse[list[BrandUsageRead]], summary="Messages and AI images per brand, this month")
async def usage_per_brand(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    from app.subscriptions.metering import pack_credits_left, used_this_period

    period = entitlements.current_period_key()
    rows = []
    for tenant in (await session.scalars(select(Tenant).order_by(Tenant.name))).all():
        ent = await entitlements.get_entitlements(session, tenant.id)
        used = await used_this_period(session, tenant.id)
        left = await pack_credits_left(session, tenant.id)
        sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant.id))
        stage = None
        if sub is not None:
            if sub.billing_exempt:
                stage = "exempt"
            elif lapsed(sub):
                stage = "paused"
            elif in_setup(sub):
                stage = "in setup"
            elif never_paid(sub):
                stage = "not paid yet"
        rows.append(BrandUsageRead(
            brand_id=tenant.id, brand_name=tenant.name, plan=ent.plan_code, status=ent.status, stage=stage, period=period,
            messages_used=used.get("message", 0), messages_allowance=ent.limit(Limit.MESSAGES),
            ai_images_used=used.get("ai_image", 0), ai_images_allowance=ent.limit(Limit.AI_IMAGES),
            message_pack_credits=left.get("message", 0), ai_image_pack_credits=left.get("ai_image", 0),
        ))  # fmt: skip
    return ok(rows, message="Usage")



class ManualPaymentWrite(BaseModel):
    # "setup_fee": the one-time setup fee paid on its own (plan_code is then ignored).
    # Packs and domain services are recorded by their own flows.
    kind: str = Field(default="plan", pattern="^(plan|setup_fee)$")
    plan_code: str = Field(min_length=2, max_length=30)
    billing_period: str = Field(default="monthly", pattern="^(monthly|yearly)$")
    amount: int = Field(gt=0, le=MAX_PRICE)  # paise received
    paid_at: datetime
    reference: str = Field(min_length=3, max_length=100)  # Razorpay payment-link id, UPI ref...
    # None: the setup fee is taken out of the first payment automatically.
    setup_fee_amount: int | None = Field(default=None, ge=0, le=MAX_PRICE)
    note: str | None = Field(default=None, max_length=1000)
    # Plan payments for a store still in setup wait for go-live, like a sign-up payment.
    # True: the store is already live (its setup record lags), start the period from paid_at.
    start_now: bool = False


class RefundWrite(BaseModel):
    amount: int = Field(gt=0, le=MAX_PRICE)
    reason: str = Field(min_length=3, max_length=500)
    reference: str | None = Field(default=None, max_length=100)
    # Required for any refund outside the first-month money-back (an exception the platform agreed to).
    outside_window: bool = False


@router.get("/platform/admin/brands/{brand_id}/payments", response_model=ApiResponse[list[PaymentRead]], summary="A brand's plan payments")
async def brand_payments(brand_id: UUID, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    from app.subscriptions.payments import history

    await _tenant(session, brand_id)
    return ok([_payment_read(p, r, d) for p, r, d in await history(session, brand_id)], message="Payments")


@router.post(
    "/platform/admin/brands/{brand_id}/payments",
    response_model=ApiResponse[PaymentRead],
    status_code=201,
    summary="Record a plan payment received outside Razorpay Subscriptions (activates or extends the plan)",
)
async def record_manual_payment(
    brand_id: UUID, data: ManualPaymentWrite, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)
):
    from app.subscriptions.models import PaymentKind
    from app.subscriptions.payments import record_charge, record_payment, refund_deadline

    tenant = await _tenant(session, brand_id)
    paid_at = data.paid_at if data.paid_at.tzinfo else data.paid_at.replace(tzinfo=timezone.utc)
    if data.kind == PaymentKind.SETUP_FEE.value:
        payment = await record_charge(
            session, brand_id, kind=PaymentKind.SETUP_FEE, amount=data.amount, paid_at=paid_at,
            reference=data.reference, provider="manual", recorded_by=admin.email, note=data.note,
        )  # fmt: skip
        what = "setup fee"
    else:
        from app.subscriptions.payments import pre_live

        waits = not data.start_now and await pre_live(session, brand_id)
        payment = await record_payment(
            session, brand_id, plan_code=data.plan_code, billing_period=data.billing_period, amount=data.amount,
            paid_at=paid_at, reference=data.reference, provider="manual", recorded_by=admin.email, note=data.note,
            setup_fee_amount=data.setup_fee_amount, prepaid=waits,
        )  # fmt: skip
        what = f"{payment.plan_code}, {payment.billing_period}" + (", starts at go-live" if payment.awaiting_go_live else "")
    summary = f"Payment {payment.receipt_number} of Rs {payment.amount / 100:.2f} recorded for {tenant.name} ({what})"
    await record_platform_action(session, brand_id, admin.email, "billing.payment_recorded", "payment", payment.id, summary=summary, request=request)
    await record_platform_event(
        session, admin.email, "billing.payment_recorded", "payment", str(payment.id), summary,
        {"kind": payment.kind, "amount": payment.amount, "subscription_amount": payment.subscription_amount, "setup_fee_amount": payment.setup_fee_amount,
         "reference": payment.reference, "paid_at": payment.paid_at, "period_end": payment.period_end,
         "awaiting_go_live": payment.awaiting_go_live},
        tenant_id=brand_id, request=request,
    )  # fmt: skip
    await session.commit()
    return ok(_payment_read(payment, 0, await refund_deadline(session, payment)), message="Payment recorded")


@router.post("/platform/admin/payments/{payment_id}/refunds", response_model=ApiResponse[PaymentRead], status_code=201, summary="Record a refund")
async def record_refund_endpoint(
    payment_id: UUID, data: RefundWrite, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)
):
    from app.subscriptions.models import PlanPayment
    from app.subscriptions.payments import record_refund, refund_deadline, refunded_so_far

    refund = await record_refund(
        session, payment_id, amount=data.amount, reason=data.reason, recorded_by=admin.email,
        reference=data.reference, outside_window=data.outside_window,
    )  # fmt: skip
    payment = await session.get(PlanPayment, payment_id)
    summary = f"Refund of Rs {refund.amount / 100:.2f} on {payment.receipt_number}" + (" (an exception to the refund rule)" if refund.outside_window else "")
    await record_platform_action(session, payment.tenant_id, admin.email, "billing.refund_recorded", "payment", payment.id, summary=summary, request=request)
    await record_platform_event(
        session, admin.email, "billing.refund_recorded", "payment", str(payment.id), summary,
        {"amount": refund.amount, "reason": refund.reason, "outside_window": refund.outside_window},
        tenant_id=payment.tenant_id, request=request,
    )  # fmt: skip
    await session.commit()
    return ok(
        _payment_read(payment, await refunded_so_far(session, payment), await refund_deadline(session, payment)),
        message="Refund recorded",
    )


# -------------------------------------------------- sign-up payments to reconcile


class DuplicatePaymentRead(BaseModel):
    id: UUID
    brand_id: UUID
    brand_name: str | None
    razorpay_order_id: str
    razorpay_payment_id: str | None
    amount: int
    plan_code: str
    paid_at: datetime | None
    paid_via: str | None
    resolved_at: datetime | None
    resolution: str | None
    resolution_reference: str | None
    resolution_note: str | None


class DuplicateResolve(BaseModel):
    resolution: str = Field(pattern="^(refunded|kept)$")
    reference: str | None = Field(default=None, max_length=100)  # the Razorpay refund id
    note: str | None = Field(default=None, max_length=1000)


async def _duplicate_read(session: AsyncSession, row) -> DuplicatePaymentRead:
    name = await session.scalar(select(Tenant.name).where(Tenant.id == row.tenant_id))
    return DuplicatePaymentRead(
        id=row.id, brand_id=row.tenant_id, brand_name=name, razorpay_order_id=row.razorpay_order_id,
        razorpay_payment_id=row.razorpay_payment_id, amount=row.amount, plan_code=row.plan_code, paid_at=row.paid_at,
        paid_via=row.paid_via, resolved_at=row.resolved_at, resolution=row.resolution,
        resolution_reference=row.resolution_reference, resolution_note=row.resolution_note,
    )  # fmt: skip


@router.get(
    "/platform/admin/billing/duplicate-payments",
    response_model=ApiResponse[list[DuplicatePaymentRead]],
    summary="Sign-up payments received after the brand had already paid: refund or settle them",
)
async def duplicate_payments(admin: PlatformAdmin, include_resolved: bool = False, session: AsyncSession = Depends(get_db)):
    from app.subscriptions import setup_fee

    rows = await setup_fee.duplicates(session, include_resolved=include_resolved)
    return ok([await _duplicate_read(session, r) for r in rows], message="Duplicate payments")


@router.post(
    "/platform/admin/billing/duplicate-payments/{row_id}/resolve",
    response_model=ApiResponse[DuplicatePaymentRead],
    summary="Mark a duplicate sign-up payment refunded (in Razorpay) or kept",
)
async def resolve_duplicate_payment(
    row_id: UUID, data: DuplicateResolve, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)
):
    from app.subscriptions import setup_fee

    row = await setup_fee.resolve_duplicate(
        session, row_id, resolution=data.resolution, actor=admin.email, reference=data.reference, note=data.note
    )
    summary = f"Duplicate sign-up payment {row.razorpay_payment_id} marked {data.resolution}"
    await record_platform_event(
        session, admin.email, "billing.duplicate_resolved", "signup_order", str(row.id), summary,
        {"resolution": data.resolution, "reference": data.reference, "amount": row.amount},
        tenant_id=row.tenant_id, request=request,
    )  # fmt: skip
    await session.commit()
    return ok(await _duplicate_read(session, row), message="Saved")
