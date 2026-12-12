"""Basic ₹699/month + ₹500 setup; yearly is two months free until 31 Dec 2026

- Basic: ₹699 a month or ₹6,990 a year, ₹500 one-time setup.
- Pro: ₹1,699 a month (unchanged) or ₹16,990 a year, ₹999 setup (unchanged).
- From 1 Jan 2027 the scheduler's yearly-offer job sets yearly back to one
  month free (app.subscriptions.yearly_offer).
- Cached Razorpay plans are cleared so the next checkout uses the new prices.

Revision ID: 27c7450bd9cd
Revises: a7c9e1f3b5d8
Create Date: 2026-12-12
"""

from typing import Sequence, Union

from alembic import op

revision: str = "27c7450bd9cd"
down_revision: Union[str, Sequence[str], None] = "a7c9e1f3b5d8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "UPDATE subscription_plans SET monthly_price = 69900, yearly_price = 699000, setup_fee = 50000,"
        " razorpay_plan_id = NULL, razorpay_yearly_plan_id = NULL WHERE code = 'BASIC'"
    )
    op.execute(
        "UPDATE subscription_plans SET yearly_price = 1699000, razorpay_yearly_plan_id = NULL WHERE code = 'PRO'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE subscription_plans SET monthly_price = 79900, yearly_price = 878900, setup_fee = 0,"
        " razorpay_plan_id = NULL, razorpay_yearly_plan_id = NULL WHERE code = 'BASIC'"
    )
    op.execute(
        "UPDATE subscription_plans SET yearly_price = 1868900, razorpay_yearly_plan_id = NULL WHERE code = 'PRO'"
    )
