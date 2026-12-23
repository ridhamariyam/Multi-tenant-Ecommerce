"""Client links: one-time prices, private links, Custom quotes, one-time payments, add-ons and the build schedule.

Five new tables, and new columns that start empty or off. The payment kinds gain
template, extra and wallet (a wider check; no row changes). The previous release
ignores all of it. Downgrade drops them, and refuses if a payment of a new kind exists.

Revision ID: b8d0f2a4c6e7
Revises: a7c9e1b3d5f8
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b8d0f2a4c6e7"
down_revision: Union[str, Sequence[str], None] = "a7c9e1b3d5f8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = postgresql.UUID(as_uuid=True)
WHEN = sa.DateTime(timezone=True)
OFF = {"nullable": False, "server_default": sa.text("false")}
SWITCHES = (("partners", "can_create_links"), ("salespeople", "can_create_links"), ("store_setups", "commission_on_hold"), ("store_setups", "balance_due_first"))
SETUP_TIMES = ("build_started_at", "review_answered_at", "approved_at")


def _times() -> list[sa.Column]:
    return [sa.Column(name, WHEN, server_default=sa.text("now()"), nullable=False) for name in ("created_at", "updated_at")]


def upgrade() -> None:
    op.create_table(
        "price_items",
        sa.Column("id", UUID, nullable=False),
        sa.Column("key", sa.String(60), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.String(255), nullable=True),
        *_times(),
        sa.PrimaryKeyConstraint("id", name="pk_price_items"),
        sa.UniqueConstraint("key", name="uq_price_items_key"),
        sa.CheckConstraint("amount >= 0", name=op.f("ck_price_items_amount_valid")),
    )
    op.create_table(
        "custom_requests",
        sa.Column("id", UUID, nullable=False),
        sa.Column("client_name", sa.String(150), nullable=False),
        sa.Column("need", sa.Text(), nullable=False),
        sa.Column("problem", sa.Text(), nullable=True),
        sa.Column("example_url", sa.String(2048), nullable=True),
        sa.Column("budget", sa.String(100), nullable=True),
        sa.Column("deadline", sa.String(100), nullable=True),
        sa.Column("partner_id", UUID, nullable=True),
        sa.Column("salesperson_id", UUID, nullable=True),
        sa.Column("asked_by", sa.String(255), nullable=False),
        sa.Column("status", sa.String(10), server_default=sa.text("'ASKED'"), nullable=False),
        sa.Column("question", sa.Text(), nullable=True),
        sa.Column("answer", sa.Text(), nullable=True),
        *[sa.Column(name, sa.Integer(), nullable=True) for name in ("setup_price", "upfront_price", "monthly_price", "yearly_price", "days")],
        sa.Column("included", sa.Text(), nullable=True),
        sa.Column("not_included", sa.Text(), nullable=True),
        sa.Column("valid_until", WHEN, nullable=True),
        sa.Column("quoted_by", sa.String(255), nullable=True),
        *_times(),
        sa.PrimaryKeyConstraint("id", name="pk_custom_requests"),
        sa.CheckConstraint("status IN ('ASKED', 'QUESTION', 'QUOTED', 'DECLINED')", name=op.f("ck_custom_requests_status_valid")),
        sa.CheckConstraint("partner_id IS NULL OR salesperson_id IS NULL", name=op.f("ck_custom_requests_one_finder")),
        sa.CheckConstraint(
            "status <> 'QUOTED' OR (setup_price > 0 AND upfront_price > 0 AND upfront_price <= setup_price"
            " AND (monthly_price > 0 OR yearly_price > 0) AND days > 0 AND valid_until IS NOT NULL)",
            name=op.f("ck_custom_requests_quote_complete"),
        ),
        sa.ForeignKeyConstraint(["partner_id"], ["partners.id"], name="fk_custom_requests_partner_id_partners", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["salesperson_id"], ["salespeople.id"], name="fk_custom_requests_salesperson_id_salespeople", ondelete="SET NULL"),
    )
    op.create_index("ix_custom_requests_status_created", "custom_requests", ["status", "created_at"])
    for column in ("partner_id", "salesperson_id"):
        op.create_index(f"ix_custom_requests_{column}", "custom_requests", [column])
    op.create_table(
        "client_links",
        sa.Column("id", UUID, nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("token_encrypted", sa.String(500), nullable=False),
        sa.Column("client_name", sa.String(150), nullable=False),
        sa.Column("shop_name", sa.String(150), nullable=False),
        sa.Column("whatsapp", sa.String(12), nullable=False),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("plan_code", sa.String(30), nullable=False),
        sa.Column("billing_period", sa.String(10), nullable=False),
        sa.Column("level", sa.String(30), nullable=False),
        sa.Column("own_domain", sa.Boolean(), **OFF),
        sa.Column("found_by", sa.String(12), nullable=False),
        sa.Column("found_by_name", sa.String(150), nullable=True),
        sa.Column("partner_id", UUID, nullable=True),
        sa.Column("salesperson_id", UUID, nullable=True),
        sa.Column("created_by", sa.String(255), nullable=False),
        sa.Column("expires_at", WHEN, nullable=False),
        *[sa.Column(name, WHEN, nullable=True) for name in ("sent_at", "opened_at", "details_at", "paid_at", "cancelled_at", "renewal_asked_at", "accepted_at")],
        sa.Column("custom_request_id", UUID, nullable=True),
        sa.Column("accepted_policies", postgresql.JSONB(), nullable=True),
        sa.Column("answers", postgresql.JSONB(), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("tenant_id", UUID, nullable=True),
        *_times(),
        sa.PrimaryKeyConstraint("id", name="pk_client_links"),
        sa.UniqueConstraint("token_hash", name="uq_client_links_token_hash"),
        sa.CheckConstraint("billing_period IN ('monthly', 'yearly')", name=op.f("ck_client_links_billing_period_valid")),
        sa.CheckConstraint("found_by IN ('me', 'partner', 'salesperson')", name=op.f("ck_client_links_found_by_valid")),
        sa.CheckConstraint("partner_id IS NULL OR salesperson_id IS NULL", name=op.f("ck_client_links_one_finder")),
        sa.ForeignKeyConstraint(["partner_id"], ["partners.id"], name="fk_client_links_partner_id_partners", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["salesperson_id"], ["salespeople.id"], name="fk_client_links_salesperson_id_salespeople", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_client_links_tenant_id_tenants", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["custom_request_id"], ["custom_requests.id"], name="fk_client_links_custom_request_id_custom_requests", ondelete="RESTRICT"),
    )
    for column in ("created_at", "partner_id", "salesperson_id", "whatsapp", "tenant_id"):
        op.create_index(f"ix_client_links_{column}", "client_links", [column])
    op.create_table(
        "charge_orders",
        sa.Column("id", UUID, nullable=False),
        sa.Column("tenant_id", UUID, nullable=True),
        sa.Column("link_id", UUID, nullable=True),
        sa.Column("purpose", sa.String(20), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("tax_amount", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("currency", sa.String(3), server_default=sa.text("'INR'"), nullable=False),
        sa.Column("details", postgresql.JSONB(), server_default=sa.text("'{}'"), nullable=False),
        sa.Column("razorpay_order_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(10), server_default=sa.text("'OPEN'"), nullable=False),
        sa.Column("razorpay_payment_id", sa.String(64), nullable=True),
        sa.Column("paid_at", WHEN, nullable=True),
        sa.Column("paid_via", sa.String(10), nullable=True),
        sa.Column("last_checked_at", WHEN, nullable=True),
        *_times(),
        sa.PrimaryKeyConstraint("id", name="pk_charge_orders"),
        sa.UniqueConstraint("razorpay_order_id", name="uq_charge_orders_razorpay_order_id"),
        sa.UniqueConstraint("razorpay_payment_id", name="uq_charge_orders_razorpay_payment_id"),
        sa.CheckConstraint("status IN ('OPEN', 'PAID', 'SUPERSEDED', 'DUPLICATE')", name=op.f("ck_charge_orders_status_valid")),
        sa.CheckConstraint("amount > 0 AND tax_amount >= 0 AND tax_amount < amount", name=op.f("ck_charge_orders_amount_valid")),
        sa.CheckConstraint("tenant_id IS NOT NULL OR link_id IS NOT NULL", name=op.f("ck_charge_orders_has_owner")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_charge_orders_tenant_id_tenants", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["link_id"], ["client_links.id"], name="fk_charge_orders_link_id_client_links", ondelete="RESTRICT"),
    )
    op.create_index("uq_charge_orders_open_link", "charge_orders", ["link_id"], unique=True, postgresql_where=sa.text("status = 'OPEN' AND link_id IS NOT NULL"))
    op.create_index("uq_charge_orders_open_tenant", "charge_orders", ["tenant_id", "purpose"], unique=True, postgresql_where=sa.text("status = 'OPEN' AND link_id IS NULL"))
    op.create_index("ix_charge_orders_status_created", "charge_orders", ["status", "created_at"])
    op.create_index("ix_charge_orders_tenant_id", "charge_orders", ["tenant_id"])
    op.create_table(
        "store_addons",
        sa.Column("id", UUID, nullable=False),
        sa.Column("tenant_id", UUID, nullable=False),
        sa.Column("key", sa.String(40), nullable=False),
        sa.Column("detail", sa.String(40), nullable=True),
        sa.Column("quantity", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("price", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("one_time", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("status", sa.String(10), server_default=sa.text("'active'"), nullable=False),
        sa.Column("ended_at", WHEN, nullable=True),
        *_times(),
        sa.PrimaryKeyConstraint("id", name="pk_store_addons"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_store_addons_tenant_id_id"),
        sa.CheckConstraint("status IN ('active', 'ended')", name=op.f("ck_store_addons_status_valid")),
        sa.CheckConstraint("quantity > 0 AND price >= 0", name=op.f("ck_store_addons_amounts_valid")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name="fk_store_addons_tenant_id_tenants", ondelete="CASCADE"),
    )
    op.create_index("uq_store_addons_active", "store_addons", ["tenant_id", "key"], unique=True, postgresql_where=sa.text("status = 'active'"))
    for table, column in SWITCHES:
        op.add_column(table, sa.Column(column, sa.Boolean(), **OFF))
    for column in SETUP_TIMES:
        op.add_column("store_setups", sa.Column(column, WHEN, nullable=True))
    _payment_kinds("'plan', 'setup_fee', 'pack', 'domain_service', 'template', 'extra', 'wallet'", "'pack', 'domain_service', 'template', 'extra', 'wallet'")


def _payment_kinds(kinds: str, one_time: str) -> None:
    for name in ("kind_valid", "kind_parts_valid"):
        op.drop_constraint(op.f(f"ck_plan_payments_{name}"), "plan_payments", type_="check")
    op.create_check_constraint(op.f("ck_plan_payments_kind_valid"), "plan_payments", f"kind IN ({kinds})")
    op.create_check_constraint(
        op.f("ck_plan_payments_kind_parts_valid"), "plan_payments",
        "(kind = 'plan' AND charge_amount = 0 AND plan_code IS NOT NULL AND billing_period IS NOT NULL"
        " AND period_start IS NOT NULL AND period_end IS NOT NULL)"
        " OR (kind = 'setup_fee' AND subscription_amount = 0 AND charge_amount = 0)"
        f" OR (kind IN ({one_time}) AND subscription_amount = 0 AND setup_fee_amount = 0)",
    )  # fmt: skip


def downgrade() -> None:
    _payment_kinds("'plan', 'setup_fee', 'pack', 'domain_service'", "'pack', 'domain_service'")
    for column in SETUP_TIMES:
        op.drop_column("store_setups", column)
    for table, column in SWITCHES:
        op.drop_column(table, column)
    for table in ("store_addons", "charge_orders", "client_links", "custom_requests", "price_items"):
        op.drop_table(table)
