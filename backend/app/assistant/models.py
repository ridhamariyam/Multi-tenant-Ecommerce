"""Questions an owner asked about their own store. Counted for the monthly limit."""

from __future__ import annotations

from sqlalchemy import CheckConstraint, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin


class AssistantQuestion(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "assistant_questions"
    __table_args__ = (
        CheckConstraint("period ~ '^[0-9]{4}-[0-9]{2}$'", name="period_valid"),
        Index("ix_assistant_questions_tenant_period", "tenant_id", "period"),
    )

    period: Mapped[str] = mapped_column(String(7), nullable=False)  # "YYYY-MM" in India
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    facts: Mapped[list | None] = mapped_column(JSONB, nullable=True)  # what the answer was made from
    asked_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
