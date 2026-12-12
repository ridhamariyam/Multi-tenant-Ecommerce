"""Referral rewards: a free month for each brand you refer that pays

- referral_rewards: one row per referred brand (referrer, status, how the
  free month was given).

Additive. Downgrade drops the table (referral history is lost).

Revision ID: f6b8d0e2a4c7
Revises: e5a7c9d1f3b6
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f6b8d0e2a4c7"
down_revision: str | Sequence[str] | None = "e5a7c9d1f3b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "referral_rewards",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "referrer_tenant_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_referral_rewards_referrer_tenant_id_tenants", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "referred_tenant_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_referral_rewards_referred_tenant_id_tenants", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(10), nullable=False, server_default=sa.text("'signed_up'")),
        sa.Column("earned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("given_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("given_how", sa.String(10), nullable=True),
        sa.Column("given_payment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("refund_reference", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id", name="pk_referral_rewards"),
        sa.UniqueConstraint("referred_tenant_id", name="uq_referral_rewards_referred_tenant_id"),
        sa.CheckConstraint("status IN ('signed_up', 'earned', 'given')", name=op.f("ck_referral_rewards_status_valid")),
        sa.CheckConstraint(
            "given_how IS NULL OR given_how IN ('extended', 'refunded')", name=op.f("ck_referral_rewards_given_how_valid")
        ),
        sa.CheckConstraint("referrer_tenant_id <> referred_tenant_id", name=op.f("ck_referral_rewards_not_self")),
    )
    op.create_index("ix_referral_rewards_referrer_tenant_id", "referral_rewards", ["referrer_tenant_id"])
    op.create_index("ix_referral_rewards_status", "referral_rewards", ["status"])


def downgrade() -> None:
    op.drop_index("ix_referral_rewards_status", table_name="referral_rewards")
    op.drop_index("ix_referral_rewards_referrer_tenant_id", table_name="referral_rewards")
    op.drop_table("referral_rewards")
