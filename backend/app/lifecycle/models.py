"""Lifecycle records the Ecommee team works from (see app.lifecycle)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin

# Where a client store is, in order. "Razorpay connected" and "Paused" are
# shown beside the stage (they can happen at any time after going live).
REGISTERED = "REGISTERED"  # signed up, adding products and details
SETUP_FEE_PAID = "SETUP_FEE_PAID"  # plan chosen, setup fee paid (not refundable)
IN_SETUP = "IN_SETUP"  # the team builds the store; deadline and revisions tracked
REVIEW = "REVIEW"  # the client sees the complete store on a private preview link
FIRST_PAYMENT = "FIRST_PAYMENT"  # first month (or year) paid; going live within 24 hours
LIVE = "LIVE"
STAGES = (REGISTERED, SETUP_FEE_PAID, IN_SETUP, REVIEW, FIRST_PAYMENT, LIVE)
STAGE_LABELS = {
    REGISTERED: "Registered",
    SETUP_FEE_PAID: "Setup fee paid",
    IN_SETUP: "In setup",
    REVIEW: "Review",
    FIRST_PAYMENT: "First payment received",
    LIVE: "Live",
}


class StoreSetup(IdMixin, TenantMixin, TimestampMixin, Base):
    """One per client store: its stage, setup deadline, revisions and who brought it."""

    __tablename__ = "store_setups"

    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_store_setups_tenant_id"),
        UniqueConstraint("tenant_id", "id", name="uq_store_setups_tenant_id_id"),
        CheckConstraint("stage IN (" + ", ".join(f"'{s}'" for s in STAGES) + ")", name="stage_valid"),
        CheckConstraint("free_revisions >= 0 AND revisions_used >= 0", name="revisions_valid"),
        CheckConstraint("commission_amount IS NULL OR commission_amount >= 0", name="commission_valid"),
    )

    stage: Mapped[str] = mapped_column(String(20), nullable=False, default=REGISTERED, server_default=text("'REGISTERED'"))
    setup_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    setup_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    free_revisions: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    revisions_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    live_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Custom only: the agreed build price (paise); half before work, half before going live.
    build_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # A quoted Custom store: the rest of the build price must be paid before it goes live.
    balance_due_first: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    # The team has begun building (until then a paid client is "Ready to build").
    build_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The client answered the latest preview: asked for a change, or approved it.
    review_answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Who brought the client, and the fixed commission per payment (paise) for
    # the client's first 12 months (None = the platform default).
    salesperson_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("salespeople.id", ondelete="SET NULL"), nullable=True
    )
    commission_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # "Commission to be decided": nobody earns automatically for this client (made through a client link).
    commission_on_hold: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


CHANGE_OPEN, CHANGE_DONE, CHANGE_DECLINED = "OPEN", "DONE", "DECLINED"
CHANGE_STATUSES = (CHANGE_OPEN, CHANGE_DONE, CHANGE_DECLINED)


class ChangeRequest(IdMixin, TenantMixin, TimestampMixin, Base):
    """A change the client asked for. Within the free revisions it is free;
    after that it is charged, quoted before any work."""

    __tablename__ = "change_requests"

    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_change_requests_tenant_id_id"),
        CheckConstraint("status IN ('OPEN', 'DONE', 'DECLINED')", name="status_valid"),
        CheckConstraint("quote_amount IS NULL OR quote_amount >= 0", name="quote_valid"),
        Index("ix_change_requests_tenant_created", "tenant_id", "created_at"),
    )

    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default=CHANGE_OPEN, server_default=text("'OPEN'"))
    # False: one of the free revisions. True: charged, quoted before work.
    charged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    quote_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)
    requested_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# What the Ecommee team is told about, in its notifications inbox.
NOTE_RAZORPAY_HELP = "razorpay_help"
NOTE_DOMAIN_REQUEST = "domain_request"
NOTE_CHANGE_REQUEST = "change_request"
NOTE_MISSED_PAYMENT = "missed_payment"
NOTE_ORDER_LIMIT = "order_limit"
NOTE_PAYMENT_PROBLEM = "payment_problem"  # money received that needs the team (unmatched, paid twice)
NOTE_SITE_ENQUIRY = "site_enquiry"  # ecommee.online enquiry form (no client yet)
NOTE_CLIENT_LINK = "client_link"  # a client asked for a new private link
NOTE_NEW_CLIENT = "new_client"  # paid through a client link: ready to build
NOTE_CUSTOM_REQUEST = "custom_request"  # a partner asked for a price, or answered a question
NOTE_PREVIEW_APPROVED = "preview_approved"
NOTE_PURCHASE = "purchase"  # a store bought a template level or its own domain
NOTE_DOMAIN_EXPIRY = "domain_expiry"  # a client's own domain runs out within 7 days
NOTE_KINDS = (
    NOTE_RAZORPAY_HELP, NOTE_DOMAIN_REQUEST, NOTE_CHANGE_REQUEST, NOTE_MISSED_PAYMENT, NOTE_ORDER_LIMIT, NOTE_SITE_ENQUIRY,
    NOTE_PAYMENT_PROBLEM, NOTE_CLIENT_LINK, NOTE_NEW_CLIENT, NOTE_CUSTOM_REQUEST, NOTE_PREVIEW_APPROVED,
    NOTE_PURCHASE, NOTE_DOMAIN_EXPIRY,
)  # fmt: skip
NOTE_LABELS = {
    NOTE_RAZORPAY_HELP: "Razorpay help request",
    NOTE_DOMAIN_REQUEST: "Custom domain request",
    NOTE_CHANGE_REQUEST: "Change request",
    NOTE_MISSED_PAYMENT: "Missed payment",
    NOTE_ORDER_LIMIT: "Order limit",
    NOTE_SITE_ENQUIRY: "Website enquiry",
    NOTE_PAYMENT_PROBLEM: "Payment problem",
    NOTE_CLIENT_LINK: "Client link",
    NOTE_NEW_CLIENT: "New client",
    NOTE_CUSTOM_REQUEST: "Custom request",
    NOTE_PREVIEW_APPROVED: "Preview approved",
    NOTE_PURCHASE: "Bought from the dashboard",
    NOTE_DOMAIN_EXPIRY: "Domain running out",
}


class TeamNotification(IdMixin, Base):
    """One item in the team's inbox. Platform-wide (not a tenant table): the
    tenant it is about is a plain reference."""

    __tablename__ = "team_notifications"

    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_team_notifications_dedupe_key"),
        CheckConstraint("status IN ('OPEN', 'DONE')", name="status_valid"),
        Index("ix_team_notifications_status_created", "status", "created_at"),
    )

    tenant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="OPEN", server_default=text("'OPEN'"))
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(String(255), nullable=True)


class Salesperson(IdMixin, TimestampMixin, Base):
    """Someone who brings clients. With an email they can sign in (a merchant account) to see their clients and commission."""

    __tablename__ = "salespeople"
    __table_args__ = (
        UniqueConstraint("email", name="uq_salespeople_email"),
        UniqueConstraint("account_id", name="uq_salespeople_account_id"),
    )

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("merchant_accounts.id", ondelete="SET NULL", name="fk_salespeople_account_id"), nullable=True
    )
    city: Mapped[str | None] = mapped_column(String(80), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Where their commission is paid. The bank account number is encrypted (app.core.secret_box).
    upi_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bank_holder_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    bank_account_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    bank_ifsc: Mapped[str | None] = mapped_column(String(11), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # May create clients and send them a private link (app.client_links). Off until the team turns it on.
    can_create_links: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    # Their commission per client payment (paise): used for their clients with no amount of their own.
    # None = the platform default.
    commission_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)
