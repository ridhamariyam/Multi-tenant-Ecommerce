"""Ecomme plans: Basic / Growth / Pro / Custom, yearly prices, setup fee, quotas.

- subscription_plans gains yearly_price, setup_fee, published_look_limit,
  monthly_message_quota, monthly_ai_images and is_public (on the price list).
- BASIC and PRO are re-priced; the retired GROWTH row is brought back as the
  middle plan; CUSTOM (per-tenant quote, not listed) is added. Every plan gets
  the full feature map. Razorpay plan ids are cleared (prices changed).
- brand_subscriptions gains billing_period (monthly/yearly) and setup_fee_paid_at.
- New tables: custom_plan_terms (tenant-owned), platform_settings (one row:
  trial days, plan tax %), platform_audit_events (operator actions).

Additive: nothing is deleted on upgrade. Brands keep their plan and data.
Downgrade restores the previous plan rows and drops the new columns/tables
(Custom terms and platform audit events are lost on downgrade).

Revision ID: c7e9a1b3d5f7
Revises: b4d6f8a0c2e4
Create Date: 2026-11-21
"""

import json
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c7e9a1b3d5f7"
down_revision: Union[str, Sequence[str], None] = "b4d6f8a0c2e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FEATURES = (
    "custom_domains", "lookbooks", "shiprocket", "email_campaigns", "abandoned_cart_emails",
    "review_request_emails", "phone_otp", "sheets_export", "gst_cod_reports", "customer_tags",
    "team_roles", "audit_log", "ai_studio",
)  # fmt: skip
ALL = {f: True for f in FEATURES}
BASIC_FEATURES = {f: f in ("custom_domains", "lookbooks") for f in FEATURES}

# code: (name, monthly, yearly, setup, products, staff, looks, messages, ai images, ai credits, sort, active, public, features)
PLANS = {
    "BASIC": ("Basic", 69900, 699000, 50000, 100, 1, 2, 0, 0, 0, 0, True, True, BASIC_FEATURES),
    "GROWTH": ("Growth", 199900, 1999000, 50000, 1000, 3, 10, 1000, 10, 20, 1, True, True, ALL),
    "PRO": ("Pro", 499900, 4999000, 50000, 10000, 10, None, 5000, 50, 100, 2, True, True, ALL),
    "CUSTOM": ("Custom", 0, 0, 0, None, None, None, 0, 0, 0, 3, True, False, ALL),
    "PLATFORM": ("Platform (internal)", 0, 0, 0, None, None, None, 100000, 1000, 1500, 9, False, False, ALL),
}
OLD_FEATURES = ("ai_studio", "lookbooks", "custom_domains", "sheets_export")
# What upgrade() overwrites, for downgrade(): (name, monthly, credits, products, staff, sort, active, features)
OLD = {
    "BASIC": ("Basic", 499900, 0, 500, 3, 0, True, {"ai_studio": False, "lookbooks": True, "custom_domains": True, "sheets_export": False}),
    "PRO": ("Pro", 899900, 200, None, 10, 1, True, {f: True for f in OLD_FEATURES}),
    "GROWTH": ("Growth", 299900, 200, None, 10, 2, False, {f: True for f in OLD_FEATURES}),
    "PLATFORM": ("Platform (internal)", 0, 1500, None, None, 9, False, {f: True for f in OLD_FEATURES}),
}  # fmt: skip


def upgrade() -> None:
    op.add_column("subscription_plans", sa.Column("yearly_price", sa.Integer(), nullable=False, server_default=sa.text("0")))
    op.add_column("subscription_plans", sa.Column("setup_fee", sa.Integer(), nullable=False, server_default=sa.text("0")))
    op.add_column("subscription_plans", sa.Column("published_look_limit", sa.Integer(), nullable=True))
    op.add_column("subscription_plans", sa.Column("monthly_message_quota", sa.Integer(), nullable=False, server_default=sa.text("0")))
    op.add_column("subscription_plans", sa.Column("monthly_ai_images", sa.Integer(), nullable=False, server_default=sa.text("0")))
    op.add_column("subscription_plans", sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.text("true")))
    op.create_check_constraint(op.f("ck_subscription_plans_prices_valid"), "subscription_plans", "yearly_price >= 0 AND setup_fee >= 0")
    op.create_check_constraint(op.f("ck_subscription_plans_quotas_valid"), "subscription_plans", "monthly_message_quota >= 0 AND monthly_ai_images >= 0")

    op.add_column(
        "brand_subscriptions",
        sa.Column("billing_period", sa.String(7), nullable=False, server_default=sa.text("'monthly'")),
    )
    op.add_column("brand_subscriptions", sa.Column("setup_fee_paid_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(op.f("ck_brand_subscriptions_billing_period_valid"), "brand_subscriptions", "billing_period IN ('monthly', 'yearly')")

    conn = op.get_bind()
    for code, (name, monthly, yearly, setup, products, staff, looks, messages, images, credits, sort, active, public, features) in PLANS.items():
        values = {
            "code": code, "name": name, "monthly": monthly, "yearly": yearly, "setup": setup, "products": products,
            "staff": staff, "looks": looks, "messages": messages, "images": images, "credits": credits, "sort": sort,
            "active": active, "public": public, "features": json.dumps(features), "id": str(uuid.uuid4()),
        }  # fmt: skip
        conn.execute(
            sa.text(
                "INSERT INTO subscription_plans (id, code, name, monthly_price, yearly_price, setup_fee, currency,"
                " monthly_ai_credits, product_limit, store_limit, staff_limit, published_look_limit,"
                " monthly_message_quota, monthly_ai_images, features, is_active, is_public, sort_order)"
                " VALUES (:id, :code, :name, :monthly, :yearly, :setup, 'INR', :credits, :products, 1, :staff, :looks,"
                " :messages, :images, CAST(:features AS jsonb), :active, :public, :sort)"
                " ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name, monthly_price = EXCLUDED.monthly_price,"
                " yearly_price = EXCLUDED.yearly_price, setup_fee = EXCLUDED.setup_fee,"
                " monthly_ai_credits = EXCLUDED.monthly_ai_credits, product_limit = EXCLUDED.product_limit,"
                " staff_limit = EXCLUDED.staff_limit, published_look_limit = EXCLUDED.published_look_limit,"
                " monthly_message_quota = EXCLUDED.monthly_message_quota, monthly_ai_images = EXCLUDED.monthly_ai_images,"
                " features = EXCLUDED.features, is_active = EXCLUDED.is_active, is_public = EXCLUDED.is_public,"
                " sort_order = EXCLUDED.sort_order, razorpay_plan_id = NULL"
            ),
            values,
        )
    # Retired plans are never listed.
    conn.execute(sa.text("UPDATE subscription_plans SET is_public = false WHERE is_active = false"))

    op.create_table(
        "custom_plan_terms",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "tenant_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_custom_plan_terms_tenant_id_tenants", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("monthly_price", sa.Integer(), nullable=False),
        sa.Column("yearly_price", sa.Integer(), nullable=False),
        sa.Column("setup_fee", sa.Integer(), nullable=False),
        sa.Column("product_limit", sa.Integer(), nullable=True),
        sa.Column("staff_limit", sa.Integer(), nullable=True),
        sa.Column("published_look_limit", sa.Integer(), nullable=True),
        sa.Column("monthly_message_quota", sa.Integer(), nullable=False),
        sa.Column("monthly_ai_images", sa.Integer(), nullable=False),
        sa.Column("features", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("updated_by", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id", name="pk_custom_plan_terms"),
        sa.UniqueConstraint("tenant_id", name="uq_custom_plan_terms_tenant_id"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_custom_plan_terms_tenant_id_id"),
        sa.CheckConstraint("monthly_price >= 0 AND yearly_price >= 0 AND setup_fee >= 0", name=op.f("ck_custom_plan_terms_prices_valid")),
        sa.CheckConstraint("monthly_message_quota >= 0 AND monthly_ai_images >= 0", name=op.f("ck_custom_plan_terms_quotas_valid")),
    )
    op.create_table(
        "platform_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("trial_days", sa.Integer(), nullable=False, server_default=sa.text("7")),
        sa.Column("plan_tax_percent", sa.Numeric(5, 2), nullable=False, server_default=sa.text("0")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_by", sa.String(255), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_platform_settings"),
        sa.CheckConstraint("id = 1", name=op.f("ck_platform_settings_single_row")),
        sa.CheckConstraint("trial_days >= 0 AND trial_days <= 90", name=op.f("ck_platform_settings_trial_days_valid")),
        sa.CheckConstraint("plan_tax_percent >= 0 AND plan_tax_percent <= 28", name=op.f("ck_platform_settings_plan_tax_valid")),
    )
    conn.execute(sa.text("INSERT INTO platform_settings (id, trial_days, plan_tax_percent) VALUES (1, 7, 0)"))
    op.create_table(
        "platform_audit_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_email", sa.String(255), nullable=False),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("entity_type", sa.String(40), nullable=False),
        sa.Column("entity_id", sa.String(80), nullable=True),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("summary", sa.String(500), nullable=False),
        sa.Column("changes", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id", name="pk_platform_audit_events"),
    )
    op.create_index("ix_platform_audit_events_created_at", "platform_audit_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_platform_audit_events_created_at", table_name="platform_audit_events")
    op.drop_table("platform_audit_events")
    op.drop_table("platform_settings")
    op.drop_table("custom_plan_terms")

    conn = op.get_bind()
    # Brands on CUSTOM go back to PRO (the closest old plan) so the row can go.
    conn.execute(sa.text(
        "UPDATE brand_subscriptions SET plan_id = (SELECT id FROM subscription_plans WHERE code = 'PRO')"
        " WHERE plan_id = (SELECT id FROM subscription_plans WHERE code = 'CUSTOM')"
    ))  # fmt: skip
    conn.execute(sa.text(
        "UPDATE brand_subscriptions SET pending_plan_id = NULL"
        " WHERE pending_plan_id = (SELECT id FROM subscription_plans WHERE code = 'CUSTOM')"
    ))  # fmt: skip
    conn.execute(sa.text("DELETE FROM subscription_plans WHERE code = 'CUSTOM'"))
    for code, (name, monthly, credits, products, staff, sort, active, features) in OLD.items():
        conn.execute(
            sa.text(
                "UPDATE subscription_plans SET name = :name, monthly_price = :monthly, monthly_ai_credits = :credits,"
                " product_limit = :products, staff_limit = :staff, sort_order = :sort, is_active = :active,"
                " features = CAST(:features AS jsonb), razorpay_plan_id = NULL WHERE code = :code"
            ),
            {"code": code, "name": name, "monthly": monthly, "credits": credits, "products": products,
             "staff": staff, "sort": sort, "active": active, "features": json.dumps(features)},
        )  # fmt: skip

    op.drop_constraint(op.f("ck_brand_subscriptions_billing_period_valid"), "brand_subscriptions", type_="check")
    op.drop_column("brand_subscriptions", "setup_fee_paid_at")
    op.drop_column("brand_subscriptions", "billing_period")
    op.drop_constraint(op.f("ck_subscription_plans_quotas_valid"), "subscription_plans", type_="check")
    op.drop_constraint(op.f("ck_subscription_plans_prices_valid"), "subscription_plans", type_="check")
    for column in ("is_public", "monthly_ai_images", "monthly_message_quota", "published_look_limit", "setup_fee", "yearly_price"):
        op.drop_column("subscription_plans", column)
