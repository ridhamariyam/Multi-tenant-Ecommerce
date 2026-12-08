"""Launch plan catalogue and the soft monthly order limit.

- subscription_plans and custom_plan_terms gain monthly_order_limit (nullable,
  NULL = unlimited). It is a soft limit: orders over it are still accepted.
- The public plans are set to the launch catalogue (prices in paise):
    Basic  ₹699 / ₹6,990 a year,   50 products,   100 orders a month,   0 messages
    Growth ₹1,499 / ₹14,990,      500 products, 1,000 orders a month, 500 messages
    Pro    ₹2,999 / ₹29,990,    5,000 products,  unlimited orders,   2,000 messages
  Setup fee (₹500), staff, lookbook and AI-image limits are unchanged.

Nothing is deleted. Downgrade drops the two columns and puts back the
previous prices and limits.

Revision ID: d0f2a4b6c8e1
Revises: c9e1f3a5b7d9
Create Date: 2026-12-08
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d0f2a4b6c8e1"
down_revision: Union[str, Sequence[str], None] = "c9e1f3a5b7d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# code: (monthly_price, yearly_price, product_limit, monthly_message_quota, monthly_order_limit)
NEW = {
    "BASIC": (69900, 699000, 50, 0, 100),
    "GROWTH": (149900, 1499000, 500, 500, 1000),
    "PRO": (299900, 2999000, 5000, 2000, None),
}
OLD = {
    "BASIC": (69900, 699000, 100, 0),
    "GROWTH": (199900, 1999000, 1000, 1000),
    "PRO": (499900, 4999000, 10000, 5000),
}


def upgrade() -> None:
    op.add_column("subscription_plans", sa.Column("monthly_order_limit", sa.Integer(), nullable=True))
    op.add_column("custom_plan_terms", sa.Column("monthly_order_limit", sa.Integer(), nullable=True))
    bind = op.get_bind()
    for code, (monthly, yearly, products, messages, orders) in NEW.items():
        bind.execute(
            sa.text(
                "UPDATE subscription_plans SET monthly_price = :m, yearly_price = :y, product_limit = :p, "
                "monthly_message_quota = :q, monthly_order_limit = :o WHERE code = :code"
            ),
            {"m": monthly, "y": yearly, "p": products, "q": messages, "o": orders, "code": code},
        )


def downgrade() -> None:
    bind = op.get_bind()
    for code, (monthly, yearly, products, messages) in OLD.items():
        bind.execute(
            sa.text(
                "UPDATE subscription_plans SET monthly_price = :m, yearly_price = :y, product_limit = :p, "
                "monthly_message_quota = :q WHERE code = :code"
            ),
            {"m": monthly, "y": yearly, "p": products, "q": messages, "code": code},
        )
    op.drop_column("custom_plan_terms", "monthly_order_limit")
    op.drop_column("subscription_plans", "monthly_order_limit")
