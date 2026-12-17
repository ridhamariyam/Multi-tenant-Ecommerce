"""Plans as in "Ecomme plans and how it works" (2026-12-17)

Additive and reversible; no row is deleted.

- New columns: subscription_plans.photo_limit and custom_plan_terms.photo_limit
  (photos per product), brand_subscriptions.billing_exempt and
  brand_subscriptions.feature_overrides (per-store switches on top of the plan).
- Basic: 3 photos per product; features = Order on WhatsApp, "Powered by
  Ecommee" footer, priority support, activity log. Prices unchanged
  (₹699 / ₹6,990 / setup ₹500, 50 products, 100 orders, 1 staff).
- Pro: ₹1,499 / ₹14,990 / setup ₹1,500, 500 products, 6 photos, 1,000 orders,
  2 staff; Pro features. Stays hidden (is_public false) for now.
- Growth retired: is_active false; any store on Growth moves to Pro.
- Custom: starting values for new quotes; existing quotes keep their terms,
  minus features that are never offered or not included right now.
- The two protected stores keep rendering exactly as today: the demo store
  (subdomain "demo") is billing-exempt, and it and the live client
  (subdomain "camaleonpayyans") get overrides that keep the new storefront
  features (Order on WhatsApp button, "Powered by" footer) off.

Every changed row is copied to plan_catalogue_backup_20261217 first;
downgrade restores those rows and drops the new columns.

Revision ID: d1e3f5a7b9c1
Revises: b9e3d5f7a1c2
Create Date: 2026-12-17
"""

import json
from datetime import datetime, timezone
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d1e3f5a7b9c1"
down_revision: Union[str, Sequence[str], None] = "b9e3d5f7a1c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BACKUP = "plan_catalogue_backup_20261217"

# Frozen copies (the migration must not change when the code does).
ALL = (
    "whatsapp_order_button", "powered_by_footer", "priority_support", "audit_log",
    "ads_tracking", "abandoned_cart_list", "product_feed", "coupons", "customer_accounts", "bulk_upload",
    "custom_domains", "theme_templates_all", "team_roles",
    "lookbooks", "theme_editor", "theme_custom_css", "theme_advanced_sections", "email_campaigns",
    "abandoned_cart_emails", "review_request_emails", "customer_tags", "gst_cod_reports", "sheets_export",
    "shiprocket", "phone_otp", "ai_studio", "ai_chat", "first_month_refund",
)  # fmt: skip
BASIC = {"whatsapp_order_button", "powered_by_footer", "priority_support", "audit_log"}
PRO = (BASIC - {"powered_by_footer"}) | {
    "ads_tracking", "abandoned_cart_list", "product_feed", "coupons", "customer_accounts", "bulk_upload",
    "custom_domains", "theme_templates_all", "team_roles",
}  # fmt: skip
NEVER_OR_NOT_INCLUDED = ("first_month_refund", "shiprocket", "phone_otp", "ai_studio", "ai_chat")
# The live client and the demo keep their storefronts exactly as they are: the
# new storefront switches stay off, and the coupon field their guest checkout
# already shows stays on (coupons are otherwise Pro only).
PROTECTED_OFF = {"whatsapp_order_button": False, "powered_by_footer": False, "coupons": True}


def _features(on: set[str]) -> str:
    return json.dumps({key: key in on for key in ALL})


def _pro_yearly() -> int:
    """Two months free until the New Year offer ends (1 Jan 2027, 00:00 IST), one month free after."""
    offer_ends = datetime(2026, 12, 31, 18, 30, tzinfo=timezone.utc)
    return 149900 * (10 if datetime.now(timezone.utc) < offer_ends else 11)


def upgrade() -> None:
    conn = op.get_bind()
    op.create_table(
        BACKUP,
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("table_name", sa.String(60), nullable=False),
        sa.Column("row_id", sa.String(60), nullable=False),
        sa.Column("data", postgresql.JSONB, nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    for table, key in (("subscription_plans", "code"), ("custom_plan_terms", "id"), ("brand_subscriptions", "id")):
        conn.execute(
            sa.text(f"INSERT INTO {BACKUP} (table_name, row_id, data) SELECT :t, {key}::text, to_jsonb(x) FROM {table} x"),
            {"t": table},
        )

    op.add_column("subscription_plans", sa.Column("photo_limit", sa.Integer, nullable=True))
    op.add_column("custom_plan_terms", sa.Column("photo_limit", sa.Integer, nullable=True))
    op.add_column(
        "brand_subscriptions", sa.Column("billing_exempt", sa.Boolean, nullable=False, server_default=sa.text("false"))
    )
    op.add_column(
        "brand_subscriptions",
        sa.Column("feature_overrides", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    )

    conn.execute(
        sa.text("UPDATE subscription_plans SET photo_limit = 3, features = CAST(:f AS jsonb) WHERE code = 'BASIC'"),
        {"f": _features(BASIC)},
    )
    conn.execute(
        sa.text(
            "UPDATE subscription_plans SET monthly_price = 149900, yearly_price = :pro_yearly, setup_fee = 150000,"
            " product_limit = 500, photo_limit = 6, staff_limit = 2, monthly_order_limit = 1000,"
            " published_look_limit = NULL, monthly_message_quota = 0, monthly_ai_images = 0, monthly_ai_credits = 0,"
            " razorpay_plan_id = NULL, razorpay_yearly_plan_id = NULL, features = CAST(:f AS jsonb)"
            " WHERE code = 'PRO'"
        ),
        {"f": _features(PRO), "pro_yearly": _pro_yearly()},
    )
    conn.execute(
        sa.text(
            "UPDATE subscription_plans SET monthly_price = 199900, yearly_price = 1999000, setup_fee = 1499900,"
            " product_limit = 500, photo_limit = 6, staff_limit = 2, monthly_order_limit = 1000,"
            " published_look_limit = NULL, monthly_message_quota = 0, monthly_ai_images = 0, monthly_ai_credits = 0,"
            " features = CAST(:f AS jsonb) WHERE code = 'CUSTOM'"
        ),
        {"f": _features(PRO)},
    )
    # Growth retired: its stores move to Pro (listed in the backup table).
    conn.execute(
        sa.text(
            "UPDATE brand_subscriptions SET plan_id = (SELECT id FROM subscription_plans WHERE code = 'PRO'),"
            " pending_plan_id = NULL"
            " WHERE plan_id = (SELECT id FROM subscription_plans WHERE code = 'GROWTH')"
        )
    )
    conn.execute(
        sa.text(
            "UPDATE brand_subscriptions SET pending_plan_id = (SELECT id FROM subscription_plans WHERE code = 'PRO')"
            " WHERE pending_plan_id = (SELECT id FROM subscription_plans WHERE code = 'GROWTH')"
        )
    )
    conn.execute(
        sa.text(
            "UPDATE subscription_plans SET is_active = false, is_public = false, name = 'Growth (retired)',"
            " features = CAST(:f AS jsonb) WHERE code = 'GROWTH'"
        ),
        {"f": _features(PRO)},
    )
    # Custom quotes: nothing never offered or not included.
    off = ", ".join(f"'{key}', false" for key in NEVER_OR_NOT_INCLUDED)
    conn.execute(sa.text(f"UPDATE custom_plan_terms SET features = features || jsonb_build_object({off})"))

    # The protected stores render exactly as today.
    overrides = json.dumps(PROTECTED_OFF)
    conn.execute(
        sa.text(
            "UPDATE brand_subscriptions b SET feature_overrides = CAST(:o AS jsonb),"
            " billing_exempt = (s.subdomain = 'demo')"
            " FROM stores s WHERE s.tenant_id = b.tenant_id AND s.subdomain IN ('demo', 'camaleonpayyans')"
        ),
        {"o": overrides},
    )


def downgrade() -> None:
    conn = op.get_bind()
    op.drop_column("brand_subscriptions", "feature_overrides")
    op.drop_column("brand_subscriptions", "billing_exempt")
    op.drop_column("custom_plan_terms", "photo_limit")
    op.drop_column("subscription_plans", "photo_limit")
    restore = {
        "subscription_plans": (
            "code",
            "name, is_active, is_public, monthly_price, yearly_price, setup_fee, product_limit, staff_limit,"
            " published_look_limit, monthly_message_quota, monthly_ai_images, monthly_ai_credits,"
            " monthly_order_limit, features, razorpay_plan_id, razorpay_yearly_plan_id",
        ),
        "custom_plan_terms": ("id", "features"),
        "brand_subscriptions": ("id", "plan_id, pending_plan_id"),
    }
    for table, (key, columns) in restore.items():
        sets = ", ".join(f"{c.strip()} = r.{c.strip()}" for c in columns.split(","))
        conn.execute(
            sa.text(
                f"UPDATE {table} t SET {sets} FROM {BACKUP} b,"
                f" LATERAL jsonb_populate_record(NULL::{table}, b.data) r"
                f" WHERE b.table_name = :t AND t.{key}::text = b.row_id"
            ),
            {"t": table},
        )
    op.drop_table(BACKUP)
