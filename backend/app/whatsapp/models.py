"""WhatsApp messages Ecommee sends for a store: the outbox, the store's settings and wallet, consent and campaigns."""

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
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin

PENDING, SENDING, SENT, DELIVERED, READ, FAILED, SKIPPED = "PENDING", "SENDING", "SENT", "DELIVERED", "READ", "FAILED", "SKIPPED"
ORDER, OFFER, PLATFORM = "order", "offer", "platform"  # platform: from Ecommee to the owner, never charged to the store
ALLOWANCE, WALLET, FREE = "allowance", "wallet", "free"
TOPUP, CHARGE, REFUND = "TOPUP", "CHARGE", "REFUND"
DRAFT, QUEUED, STOPPED = "DRAFT", "QUEUED", "STOPPED"


class WhatsAppSettings(IdMixin, TenantMixin, TimestampMixin, Base):
    """One row per store. Locked while a message is charged, so parallel sends never overspend."""

    __tablename__ = "whatsapp_settings"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_whatsapp_settings_tenant_id"),
        CheckConstraint("balance >= 0", name="balance_not_negative"),
        CheckConstraint("daily_limit BETWEEN 1 AND 100000", name="daily_limit_valid"),
        CheckConstraint("low_balance >= 0", name="low_balance_valid"),
    )

    order_updates: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    cod_confirmation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    cart_reminders: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    daily_summary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # When order updates / cash confirmation were switched on: earlier orders are never messaged.
    order_updates_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cod_confirmation_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    daily_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=1000, server_default="1000")
    balance: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")  # paise
    low_balance: Mapped[int] = mapped_column(Integer, nullable=False, default=5000, server_default="5000")  # alert below this
    # Set when the alert goes out; cleared by a top-up, so each time it runs low is told once.
    low_alert_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WhatsAppMessage(IdMixin, TenantMixin, TimestampMixin, Base):
    """One message to one person. What it cost is kept here, so a retry can never charge again."""

    __tablename__ = "whatsapp_messages"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_whatsapp_messages_dedupe_key"),
        UniqueConstraint("link_code", name="uq_whatsapp_messages_link_code"),
        CheckConstraint("kind IN ('order', 'offer', 'platform')", name="kind_valid"),
        CheckConstraint("charge IS NULL OR charge IN ('allowance', 'wallet', 'free')", name="charge_valid"),
        CheckConstraint("price >= 0", name="price_valid"),
        Index("ix_whatsapp_messages_due", "status", "send_after"),
        Index("ix_whatsapp_messages_usage", "tenant_id", "period", "kind"),
        Index("ix_whatsapp_messages_provider_id", "provider_id"),
        Index("ix_whatsapp_messages_wa_id", "wa_id"),
        Index("ix_whatsapp_messages_campaign_id", "campaign_id"),
    )

    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    template: Mapped[str] = mapped_column(String(40), nullable=False)
    to_phone: Mapped[str] = mapped_column(String(16), nullable=False)
    params: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=text("'[]'"))
    # The message's button opens ecommee.online/w/<link_code>, which goes on to link_url.
    link_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    link_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("whatsapp_campaigns.id", name="fk_whatsapp_messages_campaign", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False, default=PENDING, server_default=PENDING)
    send_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)  # too old to be useful: skipped
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    provider_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    wa_id: Mapped[str | None] = mapped_column(String(200), nullable=True)  # WhatsApp's own id: what a reply refers to
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)  # why it failed or was skipped
    charge: Mapped[str | None] = mapped_column(String(10), nullable=True)
    price: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")  # paise taken from the wallet
    period: Mapped[str | None] = mapped_column(String(7), nullable=True)  # "YYYY-MM" in India
    charged_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WhatsAppWalletEntry(IdMixin, TenantMixin, TimestampMixin, Base):
    """Every change to a store's balance. Never edited: the balance is their sum."""

    __tablename__ = "whatsapp_wallet_entries"
    __table_args__ = (
        UniqueConstraint("reference", name="uq_whatsapp_wallet_entries_reference"),
        CheckConstraint("(kind = 'CHARGE' AND amount < 0) OR (kind IN ('TOPUP', 'REFUND') AND amount > 0)", name="amount_matches_kind"),
        Index("ix_whatsapp_wallet_entries_tenant", "tenant_id", "created_at"),
    )

    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reference: Mapped[str] = mapped_column(String(100), nullable=False)  # payment, or charge:/refund: + message


class WhatsAppConsent(IdMixin, TenantMixin, TimestampMixin, Base):
    """Whether a phone number agreed to this store's offers. No row: never asked, so no offers."""

    __tablename__ = "whatsapp_consents"
    __table_args__ = (UniqueConstraint("tenant_id", "phone", name="uq_whatsapp_consents_tenant_phone"),)

    phone: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    agreed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str | None] = mapped_column(String(20), nullable=True)  # checkout | cart
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WhatsAppCampaign(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "whatsapp_campaigns"
    __table_args__ = (Index("ix_whatsapp_campaigns_tenant_id", "tenant_id"),)

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    audience: Mapped[str] = mapped_column(String(20), nullable=False, default="ALL", server_default="ALL")  # ALL | ORDERED_90
    status: Mapped[str] = mapped_column(String(10), nullable=False, default=DRAFT, server_default=DRAFT)
    recipients: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
