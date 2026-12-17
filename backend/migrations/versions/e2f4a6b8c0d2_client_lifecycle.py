"""Client lifecycle: setup stage, change requests, team inbox, salespeople

Additive and reversible (downgrade drops only what this adds).

- salespeople: a simple list (name, phone), no login.
- store_setups: one per store: stage (Registered → Setup fee paid → In setup
  → Review → First payment → Live), setup deadline, free revisions and
  revisions used, Custom build price, salesperson and per-client commission.
- change_requests: client change requests (free within the free revisions,
  then charged and quoted before work).
- team_notifications: the Ecomme team's inbox.
- brand_subscriptions.paused_at / paused_reason: a pause set by the team.
- platform_settings.default_commission: ₹150 per client payment.
- stores.meta_pixel_id / ga_measurement_id: Pro ads tracking.
- carts.contact_*: contact typed at checkout (Pro abandoned cart list).

Existing stores get a store_setups row: a store billed by hand on its trial
with the setup fee paid is In setup (deadline = fee paid + 7 days on Basic,
10 on Pro); a published store with an active plan, or an exempt/internal
store, is Live; everything else is Registered.

Revision ID: e2f4a6b8c0d2
Revises: d1e3f5a7b9c1
Create Date: 2026-12-17
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e2f4a6b8c0d2"
down_revision: Union[str, Sequence[str], None] = "d1e3f5a7b9c1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = postgresql.UUID(as_uuid=True)
STAGES = ("REGISTERED", "SETUP_FEE_PAID", "IN_SETUP", "REVIEW", "FIRST_PAYMENT", "LIVE")


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    ]


def upgrade() -> None:
    op.create_table(
        "salespeople",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("phone", sa.String(20), nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.text("true")),
        *_timestamps(),
    )
    op.create_table(
        "store_setups",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stage", sa.String(20), nullable=False, server_default=sa.text("'REGISTERED'")),
        sa.Column("setup_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("setup_deadline", sa.Date, nullable=True),
        sa.Column("free_revisions", sa.Integer, nullable=False, server_default=sa.text("1")),
        sa.Column("revisions_used", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("live_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("build_price", sa.Integer, nullable=True),
        sa.Column("salesperson_id", UUID, sa.ForeignKey("salespeople.id", ondelete="SET NULL"), nullable=True),
        sa.Column("commission_amount", sa.Integer, nullable=True),
        sa.Column("note", sa.Text, nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("tenant_id", name="uq_store_setups_tenant_id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_store_setups_tenant_id_id"),
        sa.CheckConstraint("stage IN (" + ", ".join(f"'{s}'" for s in STAGES) + ")", name=op.f("ck_store_setups_stage_valid")),
        sa.CheckConstraint("free_revisions >= 0 AND revisions_used >= 0", name=op.f("ck_store_setups_revisions_valid")),
        sa.CheckConstraint(
            "commission_amount IS NULL OR commission_amount >= 0", name=op.f("ck_store_setups_commission_valid")
        ),
    )
    op.create_table(
        "change_requests",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default=sa.text("'OPEN'")),
        sa.Column("charged", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("quote_amount", sa.Integer, nullable=True),
        sa.Column("requested_by", sa.String(255), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("tenant_id", "id", name="uq_change_requests_tenant_id_id"),
        sa.CheckConstraint("status IN ('OPEN', 'DONE', 'DECLINED')", name=op.f("ck_change_requests_status_valid")),
        sa.CheckConstraint("quote_amount IS NULL OR quote_amount >= 0", name=op.f("ck_change_requests_quote_valid")),
    )
    op.create_index("ix_change_requests_tenant_created", "change_requests", ["tenant_id", "created_at"])
    op.create_table(
        "team_notifications",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("tenant_id", UUID, nullable=True),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text, nullable=True),
        sa.Column("status", sa.String(10), nullable=False, server_default=sa.text("'OPEN'")),
        sa.Column("dedupe_key", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", sa.String(255), nullable=True),
        sa.UniqueConstraint("dedupe_key", name="uq_team_notifications_dedupe_key"),
        sa.CheckConstraint("status IN ('OPEN', 'DONE')", name=op.f("ck_team_notifications_status_valid")),
    )
    op.create_index("ix_team_notifications_status_created", "team_notifications", ["status", "created_at"])

    op.add_column("brand_subscriptions", sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("brand_subscriptions", sa.Column("paused_reason", sa.String(300), nullable=True))
    op.add_column(
        "platform_settings",
        sa.Column("default_commission", sa.Integer, nullable=False, server_default=sa.text("15000")),
    )
    op.add_column("stores", sa.Column("meta_pixel_id", sa.String(20), nullable=True))
    op.add_column("stores", sa.Column("ga_measurement_id", sa.String(20), nullable=True))
    op.add_column("carts", sa.Column("contact_name", sa.String(120), nullable=True))
    op.add_column("carts", sa.Column("contact_phone", sa.String(20), nullable=True))
    op.add_column("carts", sa.Column("contact_email", sa.String(255), nullable=True))
    op.add_column("carts", sa.Column("contact_at", sa.DateTime(timezone=True), nullable=True))

    # A stage for every existing store.
    op.execute(
        """
        INSERT INTO store_setups (id, tenant_id, stage, setup_started_at, setup_deadline, free_revisions, live_at)
        SELECT gen_random_uuid(), t.id,
          CASE
            WHEN b.billing_exempt OR p.code = 'PLATFORM' THEN 'LIVE'
            WHEN b.status = 'TRIALING' AND b.billing_provider = 'manual' AND b.setup_fee_paid_at IS NOT NULL THEN 'IN_SETUP'
            WHEN s.published AND b.status = 'ACTIVE' THEN 'LIVE'
            ELSE 'REGISTERED'
          END,
          CASE WHEN b.setup_fee_paid_at IS NOT NULL AND b.status = 'TRIALING' THEN b.setup_fee_paid_at END,
          CASE WHEN b.setup_fee_paid_at IS NOT NULL AND b.status = 'TRIALING'
               THEN (b.setup_fee_paid_at AT TIME ZONE 'Asia/Kolkata')::date
                    + CASE p.code WHEN 'PRO' THEN 10 WHEN 'CUSTOM' THEN 30 ELSE 7 END END,
          CASE p.code WHEN 'BASIC' THEN 1 ELSE 2 END,
          CASE WHEN s.published AND (b.status = 'ACTIVE' OR b.billing_exempt) THEN s.published_at END
        FROM tenants t
        LEFT JOIN stores s ON s.tenant_id = t.id
        LEFT JOIN brand_subscriptions b ON b.tenant_id = t.id
        LEFT JOIN subscription_plans p ON p.id = b.plan_id
        """
    )


def downgrade() -> None:
    for column in ("contact_at", "contact_email", "contact_phone", "contact_name"):
        op.drop_column("carts", column)
    op.drop_column("stores", "ga_measurement_id")
    op.drop_column("stores", "meta_pixel_id")
    op.drop_column("platform_settings", "default_commission")
    op.drop_column("brand_subscriptions", "paused_reason")
    op.drop_column("brand_subscriptions", "paused_at")
    op.drop_index("ix_team_notifications_status_created", table_name="team_notifications")
    op.drop_table("team_notifications")
    op.drop_index("ix_change_requests_tenant_created", table_name="change_requests")
    op.drop_table("change_requests")
    op.drop_table("store_setups")
    op.drop_table("salespeople")
