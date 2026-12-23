"""A store's theme: the published document shoppers see, an optional draft, and history.

One row per brand in store_themes (a brand has one store). Every publish
appends a store_theme_versions row, so any earlier look can be restored.
Documents are stored as JSON that has passed app.themes.schemas.ThemeDocument.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin
from app.themes.constants import HISTORY_TEMPLATES, TEMPLATES, VERSION_SOURCES


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class StoreTheme(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "store_themes"

    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_store_themes_tenant"),
        UniqueConstraint("tenant_id", "id", name="uq_store_themes_tenant_id_id"),
        CheckConstraint(_in("template", TEMPLATES), name="template_valid"),
        CheckConstraint("published_version > 0", name="published_version_valid"),
        CheckConstraint("(draft IS NULL) = (draft_updated_at IS NULL)", name="draft_has_timestamp"),
    )

    # The published document's template (kept in step with stores.theme).
    template: Mapped[str] = mapped_column(String(20), nullable=False)
    published: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    published_version: Mapped[int] = mapped_column(Integer, nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # none_as_null: no draft is SQL NULL, not the JSON value null.
    draft: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    draft_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # A new template the team is building while the published one stays live; shown only with the store's private link.
    private_build: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    draft_updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class StoreThemeVersion(IdMixin, TenantMixin, Base):
    """One published look, kept for restoring. Never changed after it is written."""

    __tablename__ = "store_theme_versions"

    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_store_theme_versions_tenant_id_id"),
        UniqueConstraint("tenant_id", "version", name="uq_store_theme_versions_tenant_version"),
        ForeignKeyConstraint(
            ["tenant_id"],
            ["store_themes.tenant_id"],
            name="fk_store_theme_versions_tenant_store_themes",
            ondelete="CASCADE",
        ),
        CheckConstraint(_in("template", HISTORY_TEMPLATES), name="template_valid"),
        CheckConstraint(_in("source", VERSION_SOURCES), name="source_valid"),
        CheckConstraint("version > 0", name="version_valid"),
        Index("ix_store_theme_versions_tenant_created", "tenant_id", "created_at"),
    )

    version: Mapped[int] = mapped_column(Integer, nullable=False)
    template: Mapped[str] = mapped_column(String(20), nullable=False)
    document: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
