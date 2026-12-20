"""WhatsApp order requests: a checkout saved when the shopper sends it on WhatsApp.

A request is not an order and not a sale. It holds what the shopper was shown
(lines, prices, delivery, total) until the store has checked the money arrived;
confirming it makes one real order through the normal order tables.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    Sequence,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.catalogue.constants import PRICE_PRECISION, PRICE_SCALE
from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin

PENDING = "PENDING"  # awaiting payment
CONFIRMED = "CONFIRMED"  # paid, checked by the store, order made
CANCELLED = "CANCELLED"
EXPIRED = "EXPIRED"
STATUSES = (PENDING, CONFIRMED, CANCELLED, EXPIRED)
_STATUS_VALUES = ", ".join(f"'{s}'" for s in STATUSES)

REQUEST_PREFIX = "WA-"
REQUEST_NUMBER_SEQUENCE = Sequence("whatsapp_request_number_seq", start=100001, metadata=Base.metadata)


class WhatsAppOrderRequest(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "whatsapp_order_requests"
    __table_args__ = (
        UniqueConstraint("request_number", name="uq_whatsapp_order_requests_number"),
        UniqueConstraint("tenant_id", "client_key", name="uq_whatsapp_order_requests_client_key"),
        UniqueConstraint("order_id", name="uq_whatsapp_order_requests_order_id"),
        CheckConstraint(f"status IN ({_STATUS_VALUES})", name="status_valid"),
        CheckConstraint("total_amount >= 0", name="total_not_negative"),
        Index("ix_whatsapp_order_requests_tenant_status_created", "tenant_id", "status", "created_at"),
        Index("ix_whatsapp_order_requests_tenant_phone", "tenant_id", "customer_phone"),
    )

    request_number: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default=PENDING, server_default=PENDING)
    # The shopper's browser sends one key per checkout: a second click returns the same request.
    client_key: Mapped[str] = mapped_column(String(100), nullable=False)
    cart_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    customer_name: Mapped[str] = mapped_column(String(150), nullable=False)
    customer_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    customer_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    marketing_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    # Delivery address as typed (billing is the same: checkout asks for one address).
    address: Mapped[dict] = mapped_column(JSONB, nullable=False)
    # What the shopper saw: the priced lines and every order column, frozen when sent.
    items: Mapped[list] = mapped_column(JSONB, nullable=False)
    order_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    coupon_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(PRICE_PRECISION, PRICE_SCALE), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(PRICE_PRECISION, PRICE_SCALE), nullable=False)
    shipping_amount: Mapped[Decimal] = mapped_column(Numeric(PRICE_PRECISION, PRICE_SCALE), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(PRICE_PRECISION, PRICE_SCALE), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(PRICE_PRECISION, PRICE_SCALE), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Filled in by the store.
    transaction_reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    received_amount: Mapped[Decimal | None] = mapped_column(Numeric(PRICE_PRECISION, PRICE_SCALE), nullable=True)
    payment_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)


class WhatsAppPaymentProof(IdMixin, TenantMixin, TimestampMixin, Base):
    """A payment screenshot. Kept in the database (never a public file); only the store's dashboard reads it."""

    __tablename__ = "whatsapp_payment_proofs"
    __table_args__ = (UniqueConstraint("request_id", name="uq_whatsapp_payment_proofs_request_id"),)

    request_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("whatsapp_order_requests.id", ondelete="CASCADE"), nullable=False
    )
    content_type: Mapped[str] = mapped_column(String(40), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
