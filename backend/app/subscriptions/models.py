"""Subscription plans and each brand's current plan."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, KeptTenantMixin, TenantMixin, TimestampMixin
from app.subscriptions.constants import BILLING_PERIODS, DEFAULT_TRIAL_DAYS, SUBSCRIPTION_STATUSES


class SubscriptionPlan(IdMixin, TimestampMixin, Base):
    __tablename__ = "subscription_plans"

    __table_args__ = (
        UniqueConstraint("code", name="uq_subscription_plans_code"),
        CheckConstraint("monthly_price >= 0", name="price_valid"),
        CheckConstraint("monthly_ai_credits >= 0", name="credits_valid"),
        CheckConstraint("yearly_price >= 0 AND setup_fee >= 0", name="prices_valid"),
        CheckConstraint("monthly_message_quota >= 0 AND monthly_ai_images >= 0", name="quotas_valid"),
    )

    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    monthly_price: Mapped[int] = mapped_column(Integer, nullable=False)  # paise, final
    yearly_price: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    # Charged once, with a brand's first payment.
    setup_fee: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR", server_default=text("'INR'"))
    monthly_ai_credits: Mapped[int] = mapped_column(Integer, nullable=False)
    product_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Photos per product (None = unlimited).
    photo_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    store_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    staff_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    published_look_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    monthly_message_quota: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    monthly_ai_images: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    # Soft: orders over it are still accepted (app.subscriptions.order_limit). None = unlimited.
    monthly_order_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    features: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    # Assignable (by checkout or the operator).
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    # Shown on the public price list (Custom is assignable but not listed).
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    # The Razorpay plan for this price on the platform's account (created on
    # first checkout; cleared when the price changes, since Razorpay plans are fixed).
    razorpay_plan_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    razorpay_yearly_plan_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class BrandSubscription(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "brand_subscriptions"

    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_brand_subscriptions_tenant"),
        CheckConstraint(
            "status IN (" + ", ".join(f"'{s}'" for s in SUBSCRIPTION_STATUSES) + ")",
            name="status_valid",
        ),
        CheckConstraint("current_period_end > current_period_start", name="period_valid"),
        CheckConstraint(
            "billing_period IN (" + ", ".join(f"'{p}'" for p in BILLING_PERIODS) + ")",
            name="billing_period_valid",
        ),
        Index("ix_brand_subscriptions_external_id", "external_subscription_id"),
    )

    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(12), nullable=False)
    billing_period: Mapped[str] = mapped_column(
        String(7), nullable=False, default="monthly", server_default=text("'monthly'")
    )
    # When the one-time setup fee was received (it is charged with the first payment only).
    setup_fee_paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # "manual" until a billing provider is connected: no money moves.
    billing_provider: Mapped[str] = mapped_column(
        String(30), nullable=False, default="manual", server_default=text("'manual'")
    )
    external_subscription_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # The plan a started (not yet paid) Razorpay checkout is for.
    pending_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subscription_plans.id", name="fk_brand_subscriptions_pending_plan_id_subscription_plans", ondelete="SET NULL"),
        nullable=True,
    )
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    trial_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    past_due_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Razorpay gave up retrying the late payment (None while it still tries): the client may pay again.
    autopay_halted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Razorpay's created_at of the newest webhook event applied to this row.
    # Older events are rejected so a delayed retry cannot undo newer state.
    provider_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set by the team for the platform's own demo store: no billing, no plan
    # limits, never paused. Features still follow the plan (and overrides).
    billing_exempt: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    # Per-store feature switches on top of the plan: {"feature": true|false}.
    # Used to keep a store exactly as it is when a plan gains a feature, and for
    # Custom extras. Features in NEVER_FEATURES / parked by a platform flag stay off.
    feature_overrides: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'"))
    # Per-store limits on top of the plan: {"products": 100}. Only for the stores the
    # team agrees it with; every other store keeps its plan's limits.
    limit_overrides: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'"))
    # Paused by the team (e.g. a missed payment by a client billed by hand): the
    # storefront shows "temporarily unavailable"; the console keeps working.
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paused_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # Extra days given by the team: the store does not pause for a late payment before this.
    grace_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Never pauses by itself, however it pays: the team is told instead and decides.
    never_auto_pause: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))


class BillingWebhookEvent(IdMixin, Base):
    """Every signed Razorpay billing webhook received, with what was done.

    The unique event id makes retries idempotent; ``outcome``/``reason``
    explain events that were ignored or rejected.
    """

    __tablename__ = "billing_webhook_events"

    __table_args__ = (
        UniqueConstraint("provider_event_id", name="uq_billing_webhook_events_provider_event_id"),
        Index("ix_billing_webhook_events_subscription", "external_subscription_id"),
    )

    provider_event_id: Mapped[str] = mapped_column(String(100), nullable=False)
    event: Mapped[str] = mapped_column(String(60), nullable=False)
    external_subscription_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    event_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    outcome: Mapped[str] = mapped_column(String(12), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class CustomPlanTerms(IdMixin, TenantMixin, TimestampMixin, Base):
    """A Custom-plan brand's own quote: prices, limits and features.

    Used only while the brand is on the CUSTOM plan; every change is audited.
    None in a limit = unlimited.
    """

    __tablename__ = "custom_plan_terms"

    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_custom_plan_terms_tenant_id"),
        UniqueConstraint("tenant_id", "id", name="uq_custom_plan_terms_tenant_id_id"),
        CheckConstraint(
            "monthly_price >= 0 AND yearly_price >= 0 AND setup_fee >= 0", name="prices_valid"
        ),
        CheckConstraint("monthly_message_quota >= 0 AND monthly_ai_images >= 0", name="quotas_valid"),
    )

    monthly_price: Mapped[int] = mapped_column(Integer, nullable=False)
    yearly_price: Mapped[int] = mapped_column(Integer, nullable=False)
    setup_fee: Mapped[int] = mapped_column(Integer, nullable=False)
    product_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    photo_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    staff_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    published_look_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    monthly_message_quota: Mapped[int] = mapped_column(Integer, nullable=False)
    monthly_ai_images: Mapped[int] = mapped_column(Integer, nullable=False)
    monthly_order_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    features: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)


class PlatformSettings(Base):
    """Platform-wide settings the operator edits in the console. Exactly one row (id = 1)."""

    __tablename__ = "platform_settings"

    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        CheckConstraint("trial_days >= 0 AND trial_days <= 90", name="trial_days_valid"),
        CheckConstraint("plan_tax_percent >= 0 AND plan_tax_percent <= 28", name="plan_tax_valid"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    trial_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=DEFAULT_TRIAL_DAYS, server_default=text(str(DEFAULT_TRIAL_DAYS))
    )
    # Tax added on top of plan prices. 0 = prices are final (no GST lines on receipts).
    plan_tax_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00"), server_default=text("0")
    )
    # Salesperson commission per client payment (paise), for the client's first
    # 12 months, unless the client has its own amount (store_setups.commission_amount).
    default_commission: Mapped[int] = mapped_column(Integer, nullable=False, default=15000, server_default=text("15000"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)


class PlatformAuditEvent(IdMixin, Base):
    """Operator actions that are not one brand's business (plans, settings, partners).

    Actions on a single brand also go to that brand's own audit log.
    """

    __tablename__ = "platform_audit_events"

    __table_args__ = (Index("ix_platform_audit_events_created_at", "created_at"),)

    actor_email: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    changes: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


USAGE_KINDS = ("message", "ai_image")


class UsageCounter(IdMixin, TenantMixin, TimestampMixin, Base):
    """What a brand used in one calendar month (period "YYYY-MM") of one kind.

    A new month is a new row, so nothing ever needs resetting. Rows are
    locked (SELECT ... FOR UPDATE) while a unit is reserved.
    """

    __tablename__ = "usage_counters"

    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_usage_counters_tenant_id_id"),
        UniqueConstraint("tenant_id", "period", "kind", name="uq_usage_counters_tenant_period_kind"),
        CheckConstraint("kind IN ('message', 'ai_image')", name="kind_valid"),
        CheckConstraint("period ~ '^[0-9]{4}-[0-9]{2}$'", name="period_valid"),
        CheckConstraint("allowance_used >= 0 AND pack_used >= 0", name="used_valid"),
    )

    period: Mapped[str] = mapped_column(String(7), nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    # Units taken from the plan's monthly allowance, and from prepaid packs.
    allowance_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    pack_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))


class CreditPack(IdMixin, TenantMixin, TimestampMixin, Base):
    """Prepaid units bought on top of the monthly allowance. Never expire; used oldest first."""

    __tablename__ = "credit_packs"

    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_credit_packs_tenant_id_id"),
        # One pack per successful payment: a repeated webhook adds nothing.
        UniqueConstraint("payment_ref", name="uq_credit_packs_payment_ref"),
        CheckConstraint("kind IN ('message', 'ai_image')", name="kind_valid"),
        CheckConstraint("credits_total > 0 AND credits_used >= 0 AND credits_used <= credits_total", name="credits_valid"),
        Index("ix_credit_packs_tenant_kind_purchased", "tenant_id", "kind", "purchased_at"),
    )

    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    pack_code: Mapped[str] = mapped_column(String(30), nullable=False)
    credits_total: Mapped[int] = mapped_column(Integer, nullable=False)
    credits_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    amount: Mapped[int] = mapped_column(Integer, nullable=False)  # paise received
    purchased_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    payment_ref: Mapped[str] = mapped_column(String(100), nullable=False)


class PackOrder(IdMixin, TenantMixin, TimestampMixin, Base):
    """A pack checkout on the platform's Razorpay account, waiting for (or done with) payment."""

    __tablename__ = "pack_orders"

    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_pack_orders_tenant_id_id"),
        UniqueConstraint("razorpay_order_id", name="uq_pack_orders_razorpay_order_id"),
        CheckConstraint("status IN ('CREATED', 'PAID')", name="status_valid"),
        CheckConstraint("amount > 0", name="amount_valid"),
    )

    pack_code: Mapped[str] = mapped_column(String(30), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)  # paise expected
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR", server_default=text("'INR'"))
    razorpay_order_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="CREATED", server_default=text("'CREATED'"))
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


SIGNUP_ORDER_STATUSES = ("OPEN", "PAID", "DUPLICATE", "SUPERSEDED")


class SignupOrder(IdMixin, TenantMixin, TimestampMixin, Base):
    """A sign-up checkout (setup fee + first period) on the platform's Razorpay account.

    Every Razorpay order made for a sign-up is kept here, so a payment is
    recognised by its order id alone (Razorpay does not have to copy the
    order's notes onto the payment). A brand has at most one OPEN order: a
    second click reuses it. An order replaced because the client chose
    another plan is SUPERSEDED but still watched, since Razorpay keeps it
    payable. A payment that arrives after the brand already paid is kept as
    DUPLICATE for the team to refund or settle; it is never recorded as a
    second sign-up payment.
    """

    __tablename__ = "signup_orders"

    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_signup_orders_tenant_id_id"),
        UniqueConstraint("razorpay_order_id", name="uq_signup_orders_razorpay_order_id"),
        UniqueConstraint("razorpay_payment_id", name="uq_signup_orders_razorpay_payment_id"),
        CheckConstraint("status IN (" + ", ".join(f"'{s}'" for s in SIGNUP_ORDER_STATUSES) + ")", name="status_valid"),
        CheckConstraint("amount > 0 AND amount = setup_fee + subscription_amount + tax_amount", name="amount_valid"),
        CheckConstraint("billing_period IN ('monthly', 'yearly')", name="billing_period_valid"),
        # One open order per brand: concurrent clicks cannot make two.
        Index("uq_signup_orders_one_open", "tenant_id", unique=True, postgresql_where=text("status = 'OPEN'")),
        Index("ix_signup_orders_status_created", "status", "created_at"),
    )

    plan_code: Mapped[str] = mapped_column(String(30), nullable=False)
    billing_period: Mapped[str] = mapped_column(String(7), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)  # paise expected, tax included
    setup_fee: Mapped[int] = mapped_column(Integer, nullable=False)
    subscription_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR", server_default=text("'INR'"))
    razorpay_order_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="OPEN", server_default=text("'OPEN'"))
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paid_via: Mapped[str | None] = mapped_column(String(10), nullable=True)  # confirm | webhook | reconcile
    plan_payment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # A DUPLICATE payment, once the team has dealt with it (refunded in Razorpay, or settled otherwise).
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    resolution: Mapped[str | None] = mapped_column(String(10), nullable=True)  # refunded | kept
    resolution_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)


SUBSCRIPTION_CHECKOUT_STATUSES = ("OPEN", "LINKED", "DUPLICATE", "CLOSED")


class SubscriptionCheckout(IdMixin, TenantMixin, TimestampMixin, Base):
    """An automatic payment (Razorpay subscription) offered to a brand, kept from the moment it is made.

    So a payment is matched even when the browser closed before saying so. OPEN: not authorised
    yet, watched by the regular check. LINKED: became the brand's subscription (it may have ended
    since). DUPLICATE: authorised although the brand was already paying; cancelled, for the team to
    refund. CLOSED: expired or cancelled unpaid.
    """

    __tablename__ = "subscription_checkouts"

    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_subscription_checkouts_tenant_id_id"),
        UniqueConstraint("razorpay_subscription_id", name="uq_subscription_checkouts_razorpay_subscription_id"),
        CheckConstraint("status IN (" + ", ".join(f"'{s}'" for s in SUBSCRIPTION_CHECKOUT_STATUSES) + ")", name="status_valid"),
        CheckConstraint("billing_period IN ('monthly', 'yearly')", name="billing_period_valid"),
        Index("ix_subscription_checkouts_status_created", "status", "created_at"),
    )

    plan_code: Mapped[str] = mapped_column(String(30), nullable=False)
    billing_period: Mapped[str] = mapped_column(String(7), nullable=False)
    razorpay_subscription_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="OPEN", server_default=text("'OPEN'"))
    # What it would charge: an unpaid one is offered again only while this is still right.
    razorpay_plan_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    first_charge: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The extras it pays for each period and, for a change to a running plan, what it changes (app.subscriptions.changes).
    change: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # A change's own amount, taken with the approval; the payment id once it is recorded.
    pay_now: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    paid_now_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    linked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    linked_via: Mapped[str | None] = mapped_column(String(10), nullable=True)  # confirm | webhook | reconcile
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # seen ended at Razorpay
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


PAYMENT_PROVIDERS = ("razorpay", "manual")


class PaymentKind(str, enum.Enum):
    PLAN = "plan"  # a plan period (plus the setup fee on the brand's first payment)
    SETUP_FEE = "setup_fee"  # the one-time setup fee paid on its own
    PACK = "pack"  # a prepaid credit pack
    DOMAIN_SERVICE = "domain_service"  # connecting the store's own domain
    TEMPLATE = "template"  # a template level, paid once
    EXTRA = "extra"  # an add-on paid on its own (the days left in a paid year)
    WALLET = "wallet"  # money added for WhatsApp messages


PAYMENT_KINDS = tuple(k.value for k in PaymentKind)


class PlanPayment(IdMixin, KeptTenantMixin, TimestampMixin, Base):
    """A payment the platform actually received from a brand, split into what it paid for.

    subscription_amount + setup_fee_amount + charge_amount + tax_amount = amount.
    Only kind "plan" has a subscription_amount (and a plan and period); setup
    fees, packs and domain services are never part of it (partner commissions
    and referral rewards are computed from plan payments only). Never deleted:
    refunds are separate rows.
    """

    __tablename__ = "plan_payments"

    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_plan_payments_tenant_id_id"),
        UniqueConstraint("provider", "reference", name="uq_plan_payments_provider_reference"),
        CheckConstraint("provider IN ('razorpay', 'manual')", name="provider_valid"),
        CheckConstraint("billing_period IN ('monthly', 'yearly')", name="billing_period_valid"),
        CheckConstraint("kind IN (" + ", ".join(f"'{k}'" for k in PAYMENT_KINDS) + ")", name="kind_valid"),
        CheckConstraint(
            "amount > 0 AND subscription_amount >= 0 AND setup_fee_amount >= 0 AND charge_amount >= 0 AND tax_amount >= 0"
            " AND amount = subscription_amount + setup_fee_amount + charge_amount + tax_amount",
            name="amounts_valid",
        ),
        CheckConstraint(
            "(kind = 'plan' AND charge_amount = 0 AND plan_code IS NOT NULL AND billing_period IS NOT NULL"
            " AND period_start IS NOT NULL AND period_end IS NOT NULL)"
            " OR (kind = 'setup_fee' AND subscription_amount = 0 AND charge_amount = 0)"
            " OR (kind IN ('pack', 'domain_service', 'template', 'extra', 'wallet') AND subscription_amount = 0 AND setup_fee_amount = 0)",
            name="kind_parts_valid",
        ),
        CheckConstraint("period_end > period_start", name="period_valid"),
        Index("ix_plan_payments_tenant_paid_at", "tenant_id", "paid_at"),
    )

    kind: Mapped[str] = mapped_column(String(15), nullable=False, default=PaymentKind.PLAN.value, server_default=text("'plan'"))
    # Plan payments only.
    plan_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    billing_period: Mapped[str | None] = mapped_column(String(7), nullable=True)
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)  # paise received
    subscription_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    setup_fee_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    # A pack's or a domain service's price (before tax).
    charge_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    tax_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    provider: Mapped[str] = mapped_column(String(10), nullable=False)
    # Razorpay payment id, or what the operator typed (payment-link id, UPI ref).
    reference: Mapped[str] = mapped_column(String(100), nullable=False)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    receipt_number: Mapped[str] = mapped_column(String(30), nullable=False)
    recorded_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Paid before the store went live (sign-up, or by hand during setup): the period
    # above is a placeholder until go-live, when it is set to the real one. paid_at is
    # always when the money arrived.
    awaiting_go_live: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))


class PlanRefund(IdMixin, KeptTenantMixin, TimestampMixin, Base):
    """Money given back for a plan payment (subscription part only; setup fees are not refundable)."""

    __tablename__ = "plan_refunds"

    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_plan_refunds_tenant_id_id"),
        CheckConstraint("amount > 0", name="amount_valid"),
        ForeignKeyConstraint(
            ["tenant_id", "payment_id"],
            ["plan_payments.tenant_id", "plan_payments.id"],
            name="fk_plan_refunds_tenant_payment_plan_payments",
            ondelete="RESTRICT",
        ),
        Index("ix_plan_refunds_tenant_payment", "tenant_id", "payment_id"),
    )

    payment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)  # paise, out of subscription_amount
    refunded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    # Recorded after the 7-day refund window (an operator decision, flagged).
    outside_window: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    recorded_by: Mapped[str] = mapped_column(String(255), nullable=False)



REFERRAL_STATUSES = ("signed_up", "earned", "given")


class ReferralReward(IdMixin, TimestampMixin, Base):
    """One brand that signed up with another brand's referral link.

    signed_up: the referred brand registered with the link.
    earned: it paid its setup fee (not refundable).
    given: the referrer got its free month (its paid period extended by a
    month, or, on Razorpay, one month of its latest charge refunded).
    Spans two brands, so it is not tenant-scoped.
    """

    __tablename__ = "referral_rewards"

    __table_args__ = (
        CheckConstraint("status IN ('signed_up', 'earned', 'given')", name="status_valid"),
        CheckConstraint("given_how IS NULL OR given_how IN ('extended', 'refunded')", name="given_how_valid"),
        CheckConstraint("referrer_tenant_id <> referred_tenant_id", name="not_self"),
        Index("ix_referral_rewards_referrer_tenant_id", "referrer_tenant_id"),
        Index("ix_referral_rewards_status", "status"),
    )

    referrer_tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    referred_tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="signed_up", server_default=text("'signed_up'"))
    earned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    given_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    given_how: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # The referrer's payment a refunded free month came out of, and Razorpay's refund id.
    given_payment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    refund_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
