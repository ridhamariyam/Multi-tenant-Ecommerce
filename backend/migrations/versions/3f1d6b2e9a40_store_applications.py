"""Store sign-up applications (ecommee.online sign-up and the platform team's review)

Revision ID: 3f1d6b2e9a40
Revises: 27c7450bd9cd
Create Date: 2026-12-12
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "3f1d6b2e9a40"
down_revision: Union[str, Sequence[str], None] = "27c7450bd9cd"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "store_applications",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'DRAFT'"), nullable=False),
        sa.Column("answers", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("plan_code", sa.String(length=50), nullable=True),
        sa.Column("billing_period", sa.String(length=10), server_default=sa.text("'monthly'"), nullable=False),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("set_up_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("live_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('DRAFT', 'SUBMITTED', 'CHANGES_REQUESTED', 'LIVE')", name=op.f("ck_store_applications_status_valid")),
        sa.CheckConstraint("billing_period IN ('monthly', 'yearly')", name=op.f("ck_store_applications_billing_period_valid")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name=op.f("fk_store_applications_tenant_id_tenants"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_store_applications")),
        sa.UniqueConstraint("tenant_id", name="uq_store_applications_tenant_id"),
    )


def downgrade() -> None:
    op.drop_table("store_applications")
