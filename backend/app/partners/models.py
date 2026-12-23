"""Referral Partner Program: partners, their network, attributed customers, earnings and payouts.

Separate from the merchant referral programme (app.subscriptions.referrals) and
from internal salespeople (app.lifecycle.Salesperson). Behind FEATURE_PARTNERS.

Money is integer paise. Earnings live in an append-only ledger (partner_ledger):
nothing edits a balance; a balance is a sum of ledger rows. A refund or a
correction is a new row that points at the one it reverses.

Rules the database enforces, so concurrent requests cannot break them:
- at most three direct partners each: invite_slot is 1..3 and (parent_id,
  invite_slot) is unique;
- a partner is never its own parent, and the parent is set once at sign-up
  (no API changes it), so the network has no cycles;
- one attribution per customer (tenant_id unique);
- one commission per contract and paid month, one reward per contract and
  level (idempotency_key unique);
- a ledger row is paid out at most once (payout_items.ledger_entry_id unique).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin
from app.partners.constants import (
    ALERT_STATUSES,
    ATTRIBUTION_STATUSES,
    LEDGER_KINDS,
    LEDGER_STATUSES,
    MAX_DIRECT_PARTNERS,
    PARTNER_STATUSES,
    PAYOUT_METHODS,
    PAYOUT_STATUSES,
)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class Partner(IdMixin, TimestampMixin, Base):
    """A referral partner: a login of its own (not a merchant account), a code, a place in the network."""

    __tablename__ = "partners"
    __table_args__ = (
        UniqueConstraint("email", name="uq_partners_email"),
        UniqueConstraint("referral_code", name="uq_partners_referral_code"),
        UniqueConstraint("parent_id", "invite_slot", name="uq_partners_parent_invite_slot"),
        CheckConstraint(_in("status", PARTNER_STATUSES), name="status_valid"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="not_own_parent"),
        CheckConstraint(
            f"(parent_id IS NULL AND invite_slot IS NULL) OR (parent_id IS NOT NULL AND invite_slot BETWEEN 1 AND {MAX_DIRECT_PARTNERS})",
            name="invite_slot_valid",
        ),
        Index("ix_partners_parent_id", "parent_id"),
    )

    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    city: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="pending", server_default=text("'pending'"))
    # One code for both links: …/register?partner=CODE (customers) and the partner sign-up ?invite=CODE.
    referral_code: Mapped[str] = mapped_column(String(16), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("partners.id", ondelete="RESTRICT"), nullable=True
    )
    invite_slot: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    # Empty for a partner the team added, until they accept the terms on their set-password link.
    terms_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # May create clients and send them a private link (app.client_links). Off until the team turns it on.
    can_create_links: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Bumped on password change and suspension: older refresh tokens stop working.
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))


class CommissionRule(IdMixin, TimestampMixin, Base):
    """What a plan earns, from a date. Versions are kept; a customer's contract copies the one in force.

    An amount left empty (NULL) is not configured: nothing is earned for it.
    Pro and Custom start unconfigured (the amounts are not decided).
    """

    __tablename__ = "partner_commission_rules"
    __table_args__ = (
        UniqueConstraint("plan_code", "version", name="uq_partner_commission_rules_plan_version"),
        CheckConstraint(
            "(monthly_commission IS NULL OR monthly_commission >= 0) AND (level1_reward IS NULL OR level1_reward >= 0)"
            " AND (level2_reward IS NULL OR level2_reward >= 0)",
            name="amounts_valid",
        ),
        CheckConstraint("commission_months BETWEEN 0 AND 120", name="months_valid"),
        CheckConstraint("hold_days BETWEEN 0 AND 365", name="hold_valid"),
    )

    plan_code: Mapped[str] = mapped_column(String(30), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    monthly_commission: Mapped[int | None] = mapped_column(Integer, nullable=True)  # paise per paid month
    commission_months: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=12, server_default=text("12"))
    level1_reward: Mapped[int | None] = mapped_column(Integer, nullable=True)  # once, immediate upstream
    level2_reward: Mapped[int | None] = mapped_column(Integer, nullable=True)  # once, second level upstream
    # Days an earning waits (the refund window) before it can be approved.
    hold_days: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=7, server_default=text("7"))
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)


class CustomerAttribution(IdMixin, TimestampMixin, Base):
    """A merchant brought by a partner. Pending from sign-up; confirmed by a verified payment."""

    __tablename__ = "partner_customer_attributions"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_partner_customer_attributions_tenant_id"),
        CheckConstraint(_in("status", ATTRIBUTION_STATUSES), name="status_valid"),
        Index("ix_partner_customer_attributions_partner_id", "partner_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False)
    partner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("partners.id", ondelete="RESTRICT"), nullable=False)
    code_used: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="pending", server_default=text("'pending'"))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # "signup" (the customer's link) or "admin" (an audited assignment by the team).
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="signup", server_default=text("'signup'"))
    assigned_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)


class CommissionContract(IdMixin, TimestampMixin, Base):
    """The terms frozen for one attributed customer when its first payment was verified.

    A later rule change never changes these. The upstream partners are recorded
    as they were at that moment.
    """

    __tablename__ = "partner_commission_contracts"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_partner_commission_contracts_tenant_id"),
        CheckConstraint("monthly_commission >= 0 AND level1_reward >= 0 AND level2_reward >= 0", name="amounts_valid"),
        Index("ix_partner_commission_contracts_partner_id", "partner_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False)
    attribution_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("partner_customer_attributions.id", ondelete="RESTRICT"), nullable=False
    )
    partner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("partners.id", ondelete="RESTRICT"), nullable=False)
    rule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("partner_commission_rules.id", ondelete="RESTRICT"), nullable=False
    )
    plan_code: Mapped[str] = mapped_column(String(30), nullable=False)
    monthly_commission: Mapped[int] = mapped_column(Integer, nullable=False)
    commission_months: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    level1_partner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("partners.id", ondelete="RESTRICT"), nullable=True
    )
    level1_reward: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    level2_partner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("partners.id", ondelete="RESTRICT"), nullable=True
    )
    level2_reward: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hold_days: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)


class LedgerEntry(IdMixin, TimestampMixin, Base):
    """One earning, or one reversal of an earning. Never deleted; only its status moves."""

    __tablename__ = "partner_ledger"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_partner_ledger_idempotency_key"),
        CheckConstraint(_in("kind", LEDGER_KINDS), name="kind_valid"),
        CheckConstraint(_in("status", LEDGER_STATUSES), name="status_valid"),
        CheckConstraint("amount <> 0", name="amount_nonzero"),
        CheckConstraint("(kind = 'reversal') = (amount < 0)", name="sign_matches_kind"),
        CheckConstraint("(kind = 'reversal') = (reverses_id IS NOT NULL)", name="reversal_points_back"),
        CheckConstraint("kind <> 'sales_commission' OR period_number >= 1", name="period_valid"),
        Index("ix_partner_ledger_partner_status", "partner_id", "status"),
        Index("ix_partner_ledger_contract_id", "contract_id"),
        Index("ix_partner_ledger_plan_payment_id", "plan_payment_id"),
        # One commission per contract and paid month, whatever the idempotency key says.
        Index("uq_partner_ledger_contract_period", "contract_id", "period_number", unique=True,
              postgresql_where=text("kind = 'sales_commission'")),
    )

    partner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("partners.id", ondelete="RESTRICT"), nullable=False)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("partner_commission_contracts.id", ondelete="RESTRICT"), nullable=True
    )
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)  # paise; negative only for reversals
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="pending", server_default=text("'pending'"))
    period_number: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)  # 1..12 for sales commissions
    plan_payment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("plan_payments.id", ondelete="RESTRICT"), nullable=True
    )
    reverses_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("partner_ledger.id", ondelete="RESTRICT"), nullable=True
    )
    hold_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    status_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status_changed_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)


class PayoutAccount(IdMixin, TimestampMixin, Base):
    """Where a partner is paid. The details are encrypted (app.core.secret_box); only a masked value is shown."""

    __tablename__ = "partner_payout_accounts"
    __table_args__ = (
        UniqueConstraint("partner_id", name="uq_partner_payout_accounts_partner_id"),
        CheckConstraint(_in("method", PAYOUT_METHODS), name="method_valid"),
    )

    partner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("partners.id", ondelete="RESTRICT"), nullable=False)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    holder_name: Mapped[str] = mapped_column(String(120), nullable=False)
    details_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    masked: Mapped[str] = mapped_column(String(60), nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by: Mapped[str | None] = mapped_column(String(255), nullable=True)


class Payout(IdMixin, TimestampMixin, Base):
    """A request to be paid the available balance, and what the team did with it. Money moves by hand."""

    __tablename__ = "partner_payouts"
    __table_args__ = (
        CheckConstraint(_in("status", PAYOUT_STATUSES), name="status_valid"),
        CheckConstraint("amount > 0", name="amount_positive"),
        Index("ix_partner_payouts_partner_status", "partner_id", "status"),
        # One payout request in progress per partner.
        Index("uq_partner_payouts_one_open", "partner_id", unique=True, postgresql_where=text("status IN ('requested', 'approved')")),
    )

    partner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("partners.id", ondelete="RESTRICT"), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="requested", server_default=text("'requested'"))
    account_masked: Mapped[str] = mapped_column(String(60), nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)


class PayoutItem(IdMixin, Base):
    """Which ledger rows a payout pays. A row is in one payout at most (unique), so nothing is paid twice."""

    __tablename__ = "partner_payout_items"
    __table_args__ = (
        UniqueConstraint("ledger_entry_id", name="uq_partner_payout_items_ledger_entry_id"),
        Index("ix_partner_payout_items_payout_id", "payout_id"),
    )

    payout_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("partner_payouts.id", ondelete="CASCADE"), nullable=False)
    ledger_entry_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("partner_ledger.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[int] = mapped_column(Integer, nullable=False)


class PartnerAlert(IdMixin, TimestampMixin, Base):
    """Something for the team to look at: possible fraud, or a payment no rule covers yet."""

    __tablename__ = "partner_alerts"
    __table_args__ = (
        CheckConstraint(_in("status", ALERT_STATUSES), name="status_valid"),
        UniqueConstraint("dedupe_key", name="uq_partner_alerts_dedupe_key"),
        Index("ix_partner_alerts_status", "status"),
    )

    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    partner_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("partners.id", ondelete="RESTRICT"), nullable=True)
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=True)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="open", server_default=text("'open'"))
    resolved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MarketingItem(IdMixin, TimestampMixin, Base):
    """The Marketing Kit: brochures, posters, scripts, FAQs and templates the team publishes for partners."""

    __tablename__ = "partner_marketing_items"
    __table_args__ = (CheckConstraint("kind IN ('brochure', 'poster', 'pricing', 'demo', 'script', 'feature', 'faq', 'whatsapp')", name="kind_valid"),)

    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
