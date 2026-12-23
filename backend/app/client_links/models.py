"""The price list for one-time choices, and the private links sent to new clients."""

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
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin

ME, PARTNER, SALESPERSON = "me", "partner", "salesperson"
FOUND_BY = (ME, PARTNER, SALESPERSON)


class PriceItem(IdMixin, TimestampMixin, Base):
    """A one-time price in paise: a template level ("level:premium") or connecting a domain ("domain:BASIC").

    Plan prices stay on the plans.
    """

    __tablename__ = "price_items"
    __table_args__ = (
        UniqueConstraint("key", name="uq_price_items_key"),
        CheckConstraint("amount >= 0", name="amount_valid"),
    )

    key: Mapped[str] = mapped_column(String(60), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)


class ClientLink(IdMixin, TimestampMixin, Base):
    """One client's private link. Not a tenant table: the store exists only once they have paid."""

    __tablename__ = "client_links"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_client_links_token_hash"),
        CheckConstraint("billing_period IN ('monthly', 'yearly')", name="billing_period_valid"),
        CheckConstraint("found_by IN ('me', 'partner', 'salesperson')", name="found_by_valid"),
        # One person earns for a client: a partner or a salesperson, never both.
        CheckConstraint("partner_id IS NULL OR salesperson_id IS NULL", name="one_finder"),
        Index("ix_client_links_created_at", "created_at"),
        Index("ix_client_links_partner_id", "partner_id"),
        Index("ix_client_links_salesperson_id", "salesperson_id"),
        Index("ix_client_links_whatsapp", "whatsapp"),
        Index("ix_client_links_tenant_id", "tenant_id"),
    )

    # Looked up by hash; the encrypted copy lets the team copy the link again.
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    token_encrypted: Mapped[str] = mapped_column(String(500), nullable=False)
    client_name: Mapped[str] = mapped_column(String(150), nullable=False)
    shop_name: Mapped[str] = mapped_column(String(150), nullable=False)
    whatsapp: Mapped[str] = mapped_column(String(12), nullable=False)  # 91 and ten digits
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    plan_code: Mapped[str] = mapped_column(String(30), nullable=False)
    billing_period: Mapped[str] = mapped_column(String(10), nullable=False)
    level: Mapped[str] = mapped_column(String(30), nullable=False)  # template level (prices.LEVELS)
    own_domain: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    extras: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'"))  # {extra: how many}
    # Who found the client. The name is kept as it was, in case the person is removed.
    found_by: Mapped[str] = mapped_column(String(12), nullable=False)
    found_by_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    partner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("partners.id", name="fk_client_links_partner_id_partners", ondelete="SET NULL"), nullable=True
    )
    salesperson_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("salespeople.id", name="fk_client_links_salesperson_id_salespeople", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[str] = mapped_column(String(255), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    details_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The client opened an expired link and asked for a new one.
    renewal_asked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # A Custom store: the team's quote this link is for.
    custom_request_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("custom_requests.id", name="fk_client_links_custom_request_id_custom_requests", ondelete="RESTRICT"), nullable=True
    )
    # The policies the client accepted on the review page: {"terms": version, ...}, and when.
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_policies: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # The same answers as the public sign-up (app.onboarding.rules), copied to the store once paid.
    answers: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'"))
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", name="fk_client_links_tenant_id_tenants", ondelete="SET NULL"), nullable=True
    )


ASKED, QUESTION, QUOTED, DECLINED = "ASKED", "QUESTION", "QUOTED", "DECLINED"


class CustomRequest(IdMixin, TimestampMixin, Base):
    """Something Basic and Pro don't have: a request for a price, and the team's quote. Only the team sets amounts."""

    __tablename__ = "custom_requests"
    __table_args__ = (
        CheckConstraint("status IN ('ASKED', 'QUESTION', 'QUOTED', 'DECLINED')", name="status_valid"),
        CheckConstraint("partner_id IS NULL OR salesperson_id IS NULL", name="one_finder"),
        CheckConstraint(
            "status <> 'QUOTED' OR (setup_price > 0 AND upfront_price > 0 AND upfront_price <= setup_price"
            " AND (monthly_price > 0 OR yearly_price > 0) AND days > 0 AND valid_until IS NOT NULL)",
            name="quote_complete",
        ),
        Index("ix_custom_requests_status_created", "status", "created_at"),
        Index("ix_custom_requests_partner_id", "partner_id"),
        Index("ix_custom_requests_salesperson_id", "salesperson_id"),
    )

    client_name: Mapped[str] = mapped_column(String(150), nullable=False)
    need: Mapped[str] = mapped_column(Text, nullable=False)
    problem: Mapped[str | None] = mapped_column(Text, nullable=True)
    example_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    budget: Mapped[str | None] = mapped_column(String(100), nullable=True)
    deadline: Mapped[str | None] = mapped_column(String(100), nullable=True)
    partner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("partners.id", name="fk_custom_requests_partner_id_partners", ondelete="SET NULL"), nullable=True
    )
    salesperson_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("salespeople.id", name="fk_custom_requests_salesperson_id_salespeople", ondelete="SET NULL"), nullable=True
    )
    asked_by: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default=ASKED, server_default=text("'ASKED'"))
    question: Mapped[str | None] = mapped_column(Text, nullable=True)  # the team's question, or why it was declined
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The quote, in paise.
    setup_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    upfront_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    monthly_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    yearly_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    included: Mapped[str | None] = mapped_column(Text, nullable=True)
    not_included: Mapped[str | None] = mapped_column(Text, nullable=True)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    quoted_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
