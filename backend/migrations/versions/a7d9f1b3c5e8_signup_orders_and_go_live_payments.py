"""Sign-up orders, and plan payments that wait for go-live.

- signup_orders: every Razorpay order made for a sign-up payment, so a payment
  is recognised by its order id (not by notes Razorpay may not copy onto the
  payment), at most one OPEN order per brand, and a second captured payment is
  kept as DUPLICATE for the team instead of being recorded again.
- plan_payments.awaiting_go_live: the payment was made before the store went
  live; its period starts at go-live. Backfilled for stores that are in setup
  with a payment today (what the code treated as "prepaid" until now).

Additive: the previous release ignores the new table and column, so a rollback
of the code keeps working on this schema. Downgrade drops both.

Revision ID: a7d9f1b3c5e8
Revises: f3c5e7a9b1d2
Create Date: 2026-12-20
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a7d9f1b3c5e8"
down_revision: Union[str, Sequence[str], None] = "f3c5e7a9b1d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "signup_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "tenant_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_signup_orders_tenant_id_tenants", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("plan_code", sa.String(30), nullable=False),
        sa.Column("billing_period", sa.String(7), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("setup_fee", sa.Integer(), nullable=False),
        sa.Column("subscription_amount", sa.Integer(), nullable=False),
        sa.Column("tax_amount", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("currency", sa.String(3), nullable=False, server_default=sa.text("'INR'")),
        sa.Column("razorpay_order_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default=sa.text("'OPEN'")),
        sa.Column("razorpay_payment_id", sa.String(64), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paid_via", sa.String(10), nullable=True),
        sa.Column("plan_payment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", sa.String(255), nullable=True),
        sa.Column("resolution", sa.String(10), nullable=True),
        sa.Column("resolution_reference", sa.String(100), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id", name="pk_signup_orders"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_signup_orders_tenant_id_id"),
        sa.UniqueConstraint("razorpay_order_id", name="uq_signup_orders_razorpay_order_id"),
        sa.UniqueConstraint("razorpay_payment_id", name="uq_signup_orders_razorpay_payment_id"),
        sa.CheckConstraint(
            "status IN ('OPEN', 'PAID', 'DUPLICATE', 'SUPERSEDED')", name=op.f("ck_signup_orders_status_valid")
        ),
        sa.CheckConstraint(
            "amount > 0 AND amount = setup_fee + subscription_amount + tax_amount", name=op.f("ck_signup_orders_amount_valid")
        ),
        sa.CheckConstraint("billing_period IN ('monthly', 'yearly')", name=op.f("ck_signup_orders_billing_period_valid")),
    )
    op.create_index(
        "uq_signup_orders_one_open", "signup_orders", ["tenant_id"], unique=True,
        postgresql_where=sa.text("status = 'OPEN'"),
    )
    op.create_index("ix_signup_orders_status_created", "signup_orders", ["status", "created_at"])

    op.add_column(
        "plan_payments",
        sa.Column("awaiting_go_live", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    # Stores in setup today (billed by hand, setup fee paid, not started): their
    # latest plan payment is the prepaid first period, as the old code read it.
    op.execute(
        """
        UPDATE plan_payments p SET awaiting_go_live = true
        FROM brand_subscriptions s
        WHERE s.tenant_id = p.tenant_id
          AND s.status = 'TRIALING' AND s.billing_provider = 'manual' AND s.setup_fee_paid_at IS NOT NULL
          AND p.kind = 'plan'
          AND p.id = (
            SELECT q.id FROM plan_payments q
            WHERE q.tenant_id = p.tenant_id AND q.kind = 'plan'
            ORDER BY q.paid_at DESC LIMIT 1
          )
        """
    )


def downgrade() -> None:
    op.drop_column("plan_payments", "awaiting_go_live")
    op.drop_index("ix_signup_orders_status_created", table_name="signup_orders")
    op.drop_index("uq_signup_orders_one_open", table_name="signup_orders")
    op.drop_table("signup_orders")
