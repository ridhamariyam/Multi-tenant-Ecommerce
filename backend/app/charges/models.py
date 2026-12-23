"""Orders for one-time payments to Ecommee, and the add-ons a store has."""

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
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin

OPEN, PAID, SUPERSEDED, DUPLICATE = "OPEN", "PAID", "SUPERSEDED", "DUPLICATE"
ORDER_STATUSES = (OPEN, PAID, SUPERSEDED, DUPLICATE)
ACTIVE, ENDED = "active", "ended"


class ChargeOrder(IdMixin, TimestampMixin, Base):
    """One Razorpay order on Ecommee's own account. Never deleted: it is a money record.

    Owned by a store, or by a client link whose store does not exist until this is paid.
    An order replaced by another choice is SUPERSEDED but still watched, since Razorpay
    keeps it payable. Money for something already paid is DUPLICATE, for the team to refund.
    """

    __tablename__ = "charge_orders"
    __table_args__ = (
        UniqueConstraint("razorpay_order_id", name="uq_charge_orders_razorpay_order_id"),
        UniqueConstraint("razorpay_payment_id", name="uq_charge_orders_razorpay_payment_id"),
        CheckConstraint("status IN ('OPEN', 'PAID', 'SUPERSEDED', 'DUPLICATE')", name="status_valid"),
        CheckConstraint("amount > 0 AND tax_amount >= 0 AND tax_amount < amount", name="amount_valid"),
        CheckConstraint("tenant_id IS NOT NULL OR link_id IS NOT NULL", name="has_owner"),
        # One open order for each thing being bought: two clicks cannot make two.
        Index("uq_charge_orders_open_link", "link_id", unique=True, postgresql_where=text("status = 'OPEN' AND link_id IS NOT NULL")),
        Index("uq_charge_orders_open_tenant", "tenant_id", "purpose", unique=True, postgresql_where=text("status = 'OPEN' AND link_id IS NULL")),
        Index("ix_charge_orders_status_created", "status", "created_at"),
        Index("ix_charge_orders_tenant_id", "tenant_id"),
    )

    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tenants.id", name="fk_charge_orders_tenant_id_tenants", ondelete="RESTRICT"), nullable=True
    )
    link_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("client_links.id", name="fk_charge_orders_link_id_client_links", ondelete="RESTRICT"), nullable=True
    )
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)  # paise, tax included
    tax_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR", server_default=text("'INR'"))
    # What was bought, at the price shown when the order was made.
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'"))
    razorpay_order_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default=OPEN, server_default=text("'OPEN'"))
    razorpay_payment_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paid_via: Mapped[str | None] = mapped_column(String(10), nullable=True)  # confirm | webhook | reconcile
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class StoreAddon(IdMixin, TenantMixin, TimestampMixin, Base):
    """Something a store has beside its plan: its own domain, a template level, an extra."""

    __tablename__ = "store_addons"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_store_addons_tenant_id_id"),
        CheckConstraint("status IN ('active', 'ended')", name="status_valid"),
        CheckConstraint("quantity > 0 AND price >= 0", name="amounts_valid"),
        Index("uq_store_addons_active", "tenant_id", "key", unique=True, postgresql_where=text("status = 'active'")),
    )

    key: Mapped[str] = mapped_column(String(40), nullable=False)  # own_domain, template, or an extra's code
    detail: Mapped[str | None] = mapped_column(String(40), nullable=True)  # a template's level
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    price: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))  # paise paid for it on its own
    one_time: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    # Extras only: the paid time, and how many the next period has (NULL: the same, 0: it ends).
    paid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    paid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default=ACTIVE, server_default=text("'active'"))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
