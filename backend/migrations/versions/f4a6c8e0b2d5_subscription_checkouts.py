"""Automatic payments offered to a brand, so a payment is matched even if the browser closed.

New table only: the previous release ignores it. Downgrade drops it.

Revision ID: f4a6c8e0b2d5
Revises: c5e7a9b1d3f6
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f4a6c8e0b2d5"
down_revision: Union[str, Sequence[str], None] = "c5e7a9b1d3f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "subscription_checkouts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "tenant_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_subscription_checkouts_tenant_id_tenants", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("plan_code", sa.String(30), nullable=False),
        sa.Column("billing_period", sa.String(7), nullable=False),
        sa.Column("razorpay_subscription_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default=sa.text("'OPEN'")),
        sa.Column("razorpay_plan_id", sa.String(64), nullable=True),
        sa.Column("first_charge", sa.Integer(), nullable=True),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("linked_via", sa.String(10), nullable=True),
        sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id", name="pk_subscription_checkouts"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_subscription_checkouts_tenant_id_id"),
        sa.UniqueConstraint("razorpay_subscription_id", name="uq_subscription_checkouts_razorpay_subscription_id"),
        sa.CheckConstraint(
            "status IN ('OPEN', 'LINKED', 'DUPLICATE', 'CLOSED')", name=op.f("ck_subscription_checkouts_status_valid")
        ),
        sa.CheckConstraint(
            "billing_period IN ('monthly', 'yearly')", name=op.f("ck_subscription_checkouts_billing_period_valid")
        ),
    )
    op.create_index("ix_subscription_checkouts_status_created", "subscription_checkouts", ["status", "created_at"])


def downgrade() -> None:
    op.drop_table("subscription_checkouts")
