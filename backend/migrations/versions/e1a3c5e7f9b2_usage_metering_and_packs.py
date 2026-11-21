"""Usage metering (messages, AI images) and prepaid packs.

- usage_counters: per brand, month ("YYYY-MM") and kind; allowance and pack
  units used. Tenant-owned, keyed (tenant_id, id).
- credit_packs: prepaid units (never expire), one per payment (unique payment_ref).
- pack_orders: pack checkouts on the platform's Razorpay account.
- ai_generation_jobs.usage_reservation: the AI-image units a job holds.
- Growth/Pro AI credit grants raised to 5x their image allowance, so the
  monthly image allowance (not internal credits) is the plan limit.

Additive. Downgrade drops the tables/column (usage history and unspent
pack credits are lost) and restores the old credit grants.

Revision ID: e1a3c5e7f9b2
Revises: d9e1f3a5b7c9
Create Date: 2026-11-21
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e1a3c5e7f9b2"
down_revision: Union[str, Sequence[str], None] = "d9e1f3a5b7c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _tenant_fk(table: str) -> sa.Column:
    return sa.Column(
        "tenant_id", postgresql.UUID(as_uuid=True),
        sa.ForeignKey("tenants.id", name=f"fk_{table}_tenant_id_tenants", ondelete="CASCADE"),
        nullable=False,
    )


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    ]


def upgrade() -> None:
    op.create_table(
        "usage_counters",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        _tenant_fk("usage_counters"),
        sa.Column("period", sa.String(7), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("allowance_used", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("pack_used", sa.Integer(), nullable=False, server_default=sa.text("0")),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_usage_counters"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_usage_counters_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "period", "kind", name="uq_usage_counters_tenant_period_kind"),
        sa.CheckConstraint("kind IN ('message', 'ai_image')", name=op.f("ck_usage_counters_kind_valid")),
        sa.CheckConstraint("period ~ '^[0-9]{4}-[0-9]{2}$'", name=op.f("ck_usage_counters_period_valid")),
        sa.CheckConstraint("allowance_used >= 0 AND pack_used >= 0", name=op.f("ck_usage_counters_used_valid")),
    )
    op.create_table(
        "credit_packs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        _tenant_fk("credit_packs"),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("pack_code", sa.String(30), nullable=False),
        sa.Column("credits_total", sa.Integer(), nullable=False),
        sa.Column("credits_used", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("purchased_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("payment_ref", sa.String(100), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_credit_packs"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_credit_packs_tenant_id_id"),
        sa.UniqueConstraint("payment_ref", name="uq_credit_packs_payment_ref"),
        sa.CheckConstraint("kind IN ('message', 'ai_image')", name=op.f("ck_credit_packs_kind_valid")),
        sa.CheckConstraint(
            "credits_total > 0 AND credits_used >= 0 AND credits_used <= credits_total", name=op.f("ck_credit_packs_credits_valid")
        ),
    )
    op.create_index("ix_credit_packs_tenant_kind_purchased", "credit_packs", ["tenant_id", "kind", "purchased_at"])
    op.create_table(
        "pack_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        _tenant_fk("pack_orders"),
        sa.Column("pack_code", sa.String(30), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default=sa.text("'INR'")),
        sa.Column("razorpay_order_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default=sa.text("'CREATED'")),
        sa.Column("razorpay_payment_id", sa.String(64), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name="pk_pack_orders"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_pack_orders_tenant_id_id"),
        sa.UniqueConstraint("razorpay_order_id", name="uq_pack_orders_razorpay_order_id"),
        sa.CheckConstraint("status IN ('CREATED', 'PAID')", name=op.f("ck_pack_orders_status_valid")),
        sa.CheckConstraint("amount > 0", name=op.f("ck_pack_orders_amount_valid")),
    )
    op.add_column("ai_generation_jobs", sa.Column("usage_reservation", postgresql.JSONB(), nullable=True))
    conn = op.get_bind()
    conn.execute(sa.text("UPDATE subscription_plans SET monthly_ai_credits = 50 WHERE code = 'GROWTH'"))
    conn.execute(sa.text("UPDATE subscription_plans SET monthly_ai_credits = 250 WHERE code = 'PRO'"))


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text("UPDATE subscription_plans SET monthly_ai_credits = 20 WHERE code = 'GROWTH'"))
    conn.execute(sa.text("UPDATE subscription_plans SET monthly_ai_credits = 100 WHERE code = 'PRO'"))
    op.drop_column("ai_generation_jobs", "usage_reservation")
    op.drop_table("pack_orders")
    op.drop_index("ix_credit_packs_tenant_kind_purchased", table_name="credit_packs")
    op.drop_table("credit_packs")
    op.drop_table("usage_counters")
