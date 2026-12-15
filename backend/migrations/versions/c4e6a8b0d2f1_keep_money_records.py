"""Money records are never deleted with their brand or order

plan_payments, plan_refunds (what brands paid the platform) and payments
(what shoppers owe or paid a brand) referenced tenants ON DELETE CASCADE, so
deleting a brand silently deleted its payment history and receipts (a
recorded ₹500 setup fee was lost this way on 2026-12-14). Now those foreign
keys are ON DELETE RESTRICT: deleting a brand (or an order) that has any of
them fails, and the brand must be paused or unpublished instead.

No data changes; only the four constraints' delete rules.

Revision ID: c4e6a8b0d2f1
Revises: b9e3d5f7a1c2
Create Date: 2026-12-15
"""

from typing import Sequence, Union

from alembic import op

revision: str = "c4e6a8b0d2f1"
down_revision: Union[str, Sequence[str], None] = "b9e3d5f7a1c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (table, constraint, columns, referred table, referred columns)
KEYS = (
    ("plan_payments", "fk_plan_payments_tenant_id_tenants", ["tenant_id"], "tenants", ["id"]),
    ("plan_refunds", "fk_plan_refunds_tenant_id_tenants", ["tenant_id"], "tenants", ["id"]),
    ("payments", "fk_payments_tenant_id_tenants", ["tenant_id"], "tenants", ["id"]),
    ("payments", "fk_payments_tenant_order_orders", ["tenant_id", "order_id"], "orders", ["tenant_id", "id"]),
)


def _set(ondelete: str) -> None:
    for table, name, columns, referred, referred_columns in KEYS:
        op.drop_constraint(name, table, type_="foreignkey")
        op.create_foreign_key(name, table, referred, columns, referred_columns, ondelete=ondelete)


def upgrade() -> None:
    _set("RESTRICT")


def downgrade() -> None:
    _set("CASCADE")
