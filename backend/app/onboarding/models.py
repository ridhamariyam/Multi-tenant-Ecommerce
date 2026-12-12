"""One sign-up application per brand: the client's answers, and where the review is."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin

DRAFT, SUBMITTED, CHANGES_REQUESTED, LIVE = "DRAFT", "SUBMITTED", "CHANGES_REQUESTED", "LIVE"
STATUSES = (DRAFT, SUBMITTED, CHANGES_REQUESTED, LIVE)
EDITABLE = (DRAFT, CHANGES_REQUESTED)


class StoreApplication(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "store_applications"

    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_store_applications_tenant_id"),
        CheckConstraint("status IN ('DRAFT', 'SUBMITTED', 'CHANGES_REQUESTED', 'LIVE')", name="status_valid"),
        CheckConstraint("billing_period IN ('monthly', 'yearly')", name="billing_period_valid"),
    )

    status: Mapped[str] = mapped_column(String(20), nullable=False, default=DRAFT, server_default=text("'DRAFT'"))
    answers: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'"))
    plan_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    billing_period: Mapped[str] = mapped_column(String(10), nullable=False, default="monthly", server_default=text("'monthly'"))
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    set_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    live_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
