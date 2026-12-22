"""New prices and limits (22 Dec 2026).

- Basic: ₹7,699 a year (was ₹7,689), 100 products (was 50).
- Pro: ₹16,499 a year (was ₹16,489), ₹500 setup (was ₹1,500), 1,000 products (was 500).

Each value changes only while it is still the old one: anything the team set by
hand is kept. A Razorpay plan has a fixed amount, so the saved yearly one is
cleared where the yearly price changes and the next yearly checkout makes a new
one. Stores already paying yearly through Razorpay keep their price.

Revision ID: b3d5f7a9c1e4
Revises: a1c3e5b7d9f2
"""

from typing import Sequence, Union

from alembic import op

revision: str = "b3d5f7a9c1e4"
down_revision: Union[str, Sequence[str], None] = "a1c3e5b7d9f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# plan code, column, old, new
CHANGES = (
    ("BASIC", "yearly_price", 768900, 769900),
    ("BASIC", "product_limit", 50, 100),
    ("PRO", "yearly_price", 1648900, 1649900),
    ("PRO", "setup_fee", 150000, 50000),
    ("PRO", "product_limit", 500, 1000),
)


def _change(code: str, column: str, old: int, new: int) -> None:
    clear = ", razorpay_yearly_plan_id = NULL" if column == "yearly_price" else ""
    op.execute(f"UPDATE subscription_plans SET {column} = {new}{clear} WHERE code = '{code}' AND {column} = {old}")


def upgrade() -> None:
    for code, column, old, new in CHANGES:
        _change(code, column, old, new)


def downgrade() -> None:
    for code, column, old, new in CHANGES:
        _change(code, column, new, old)
