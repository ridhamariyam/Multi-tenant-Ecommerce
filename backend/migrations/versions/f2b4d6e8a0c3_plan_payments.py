"""Plan payments and refunds; yearly Razorpay plan ids.

- plan_payments: every payment the platform receives from a brand (Razorpay
  or recorded by an operator), by kind: plan (subscription, plus the setup
  fee on the first), setup_fee, pack, domain_service. Split into
  subscription, setup fee, other charge and tax. Tenant-owned, keyed
  (tenant_id, id); unique (provider, reference).
- plan_refunds: refunds of the subscription part, FK (tenant_id, payment_id).
- subscription_plans.razorpay_yearly_plan_id.

Additive. Downgrade drops these (payment history recorded since is lost:
back it up first).

Revision ID: f2b4d6e8a0c3
Revises: e1a3c5e7f9b2
Create Date: 2026-11-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f2b4d6e8a0c3"
down_revision: str | Sequence[str] | None = "e1a3c5e7f9b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Kept in step with app.subscriptions.models.PlanPayment.
KIND_VALID = "kind IN ('plan', 'setup_fee', 'pack', 'domain_service')"
AMOUNTS_VALID = (
    "amount > 0 AND subscription_amount >= 0 AND setup_fee_amount >= 0 AND charge_amount >= 0 AND tax_amount >= 0"
    " AND amount = subscription_amount + setup_fee_amount + charge_amount + tax_amount"
)
KIND_PARTS_VALID = (
    "(kind = 'plan' AND charge_amount = 0 AND plan_code IS NOT NULL AND billing_period IS NOT NULL"
    " AND period_start IS NOT NULL AND period_end IS NOT NULL)"
    " OR (kind = 'setup_fee' AND subscription_amount = 0 AND charge_amount = 0)"
    " OR (kind IN ('pack', 'domain_service') AND subscription_amount = 0 AND setup_fee_amount = 0)"
)


def _common(table: str) -> list:
    return [
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "tenant_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name=f"fk_{table}_tenant_id_tenants", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    ]


def upgrade() -> None:
    op.add_column("subscription_plans", sa.Column("razorpay_yearly_plan_id", sa.String(64), nullable=True))
    op.create_table(
        "plan_payments",
        *_common("plan_payments"),
        sa.Column("kind", sa.String(15), nullable=False, server_default=sa.text("'plan'")),
        sa.Column("plan_code", sa.String(30), nullable=True),
        sa.Column("billing_period", sa.String(7), nullable=True),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("subscription_amount", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("setup_fee_amount", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("charge_amount", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("tax_amount", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("provider", sa.String(10), nullable=False),
        sa.Column("reference", sa.String(100), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("receipt_number", sa.String(30), nullable=False),
        sa.Column("recorded_by", sa.String(255), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_plan_payments"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_plan_payments_tenant_id_id"),
        sa.UniqueConstraint("provider", "reference", name="uq_plan_payments_provider_reference"),
        sa.CheckConstraint("provider IN ('razorpay', 'manual')", name=op.f("ck_plan_payments_provider_valid")),
        sa.CheckConstraint("billing_period IN ('monthly', 'yearly')", name=op.f("ck_plan_payments_billing_period_valid")),
        sa.CheckConstraint(KIND_VALID, name=op.f("ck_plan_payments_kind_valid")),
        sa.CheckConstraint(AMOUNTS_VALID, name=op.f("ck_plan_payments_amounts_valid")),
        sa.CheckConstraint(KIND_PARTS_VALID, name=op.f("ck_plan_payments_kind_parts_valid")),
        sa.CheckConstraint("period_end > period_start", name=op.f("ck_plan_payments_period_valid")),
    )
    op.create_index("ix_plan_payments_tenant_paid_at", "plan_payments", ["tenant_id", "paid_at"])
    op.create_table(
        "plan_refunds",
        *_common("plan_refunds"),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reference", sa.String(100), nullable=True),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("outside_window", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("recorded_by", sa.String(255), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_plan_refunds"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_plan_refunds_tenant_id_id"),
        sa.CheckConstraint("amount > 0", name=op.f("ck_plan_refunds_amount_valid")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "payment_id"], ["plan_payments.tenant_id", "plan_payments.id"],
            name="fk_plan_refunds_tenant_payment_plan_payments", ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_plan_refunds_tenant_payment", "plan_refunds", ["tenant_id", "payment_id"])


def downgrade() -> None:
    op.drop_index("ix_plan_refunds_tenant_payment", table_name="plan_refunds")
    op.drop_table("plan_refunds")
    op.drop_index("ix_plan_payments_tenant_paid_at", table_name="plan_payments")
    op.drop_table("plan_payments")
    op.drop_column("subscription_plans", "razorpay_yearly_plan_id")
