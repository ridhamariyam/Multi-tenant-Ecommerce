"""Pricing from 19 Dec 2026: Custom setup ₹9,999; the December yearly offer ends.

- Custom's starting setup fee: ₹14,999 -> ₹9,999 (only while it is still the old
  default; a value the team set by hand is kept). Clients' own Custom quotes
  (custom_plan_terms) are their agreements and are not touched.
- Basic and Pro yearly: from the December offer (10 months) to the regular
  11 months, as the yearly-offer job would have done on 1 Jan 2027. Only while
  the price is still the offer price. The cached Razorpay yearly plan is
  cleared so the next yearly checkout uses the new price. Brands already paying
  yearly keep theirs (their Razorpay subscription has its own plan).

Revision ID: e2b4c6d8f0a1
Revises: d7f9b1c3e5a8
"""

from typing import Sequence, Union

from alembic import op

revision: str = "e2b4c6d8f0a1"
down_revision: Union[str, Sequence[str], None] = "d7f9b1c3e5a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE subscription_plans SET setup_fee = 999900 WHERE code = 'CUSTOM' AND setup_fee = 1499900")
    op.execute(
        "UPDATE subscription_plans SET yearly_price = monthly_price * 11, razorpay_yearly_plan_id = NULL"
        " WHERE code IN ('BASIC', 'PRO') AND monthly_price > 0 AND yearly_price = monthly_price * 10"
    )


def downgrade() -> None:
    op.execute("UPDATE subscription_plans SET setup_fee = 1499900 WHERE code = 'CUSTOM' AND setup_fee = 999900")
    op.execute(
        "UPDATE subscription_plans SET yearly_price = monthly_price * 10, razorpay_yearly_plan_id = NULL"
        " WHERE code IN ('BASIC', 'PRO') AND monthly_price > 0 AND yearly_price = monthly_price * 11"
    )
