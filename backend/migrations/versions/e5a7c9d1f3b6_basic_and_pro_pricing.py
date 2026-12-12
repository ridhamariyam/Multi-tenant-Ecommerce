"""Two plans on sale: Basic ₹799 (no setup fee) and Pro ₹1,699 (+ ₹999 setup)

- Basic: ₹799 a month or ₹8,789 a year (one month free), no setup fee.
- Pro: ₹1,699 a month or ₹18,689 a year (one month free), ₹999 one-time setup.
- Growth is hidden (no new sign-ups); brands already on it keep it.
- New Pro features: ai_chat and first_month_refund (Pro, Custom, Platform).
- Cached Razorpay plan ids for Basic and Pro are cleared so the next
  checkout creates Razorpay plans at the new prices.

Revision ID: e5a7c9d1f3b6
Revises: a3c5e7f9b1d2
Create Date: 2026-12-12
"""

from typing import Sequence, Union

from alembic import op

revision: str = "e5a7c9d1f3b6"
down_revision: Union[str, Sequence[str], None] = "a3c5e7f9b1d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW = '{"ai_chat": %s, "first_month_refund": %s}'


def upgrade() -> None:
    op.execute(
        "UPDATE subscription_plans SET monthly_price = 79900, yearly_price = 878900, setup_fee = 0,"
        " razorpay_plan_id = NULL, razorpay_yearly_plan_id = NULL WHERE code = 'BASIC'"
    )
    op.execute(
        "UPDATE subscription_plans SET monthly_price = 169900, yearly_price = 1868900, setup_fee = 99900,"
        " razorpay_plan_id = NULL, razorpay_yearly_plan_id = NULL WHERE code = 'PRO'"
    )
    op.execute("UPDATE subscription_plans SET is_public = false WHERE code = 'GROWTH'")
    on, off = NEW % ("true", "true"), NEW % ("false", "false")
    op.execute(f"UPDATE subscription_plans SET features = features || '{on}'::jsonb WHERE code IN ('PRO', 'CUSTOM', 'PLATFORM')")
    op.execute(f"UPDATE subscription_plans SET features = features || '{off}'::jsonb WHERE code NOT IN ('PRO', 'CUSTOM', 'PLATFORM')")


def downgrade() -> None:
    op.execute("UPDATE subscription_plans SET features = features - 'ai_chat' - 'first_month_refund'")
    op.execute("UPDATE subscription_plans SET is_public = true WHERE code = 'GROWTH'")
    op.execute(
        "UPDATE subscription_plans SET monthly_price = 299900, yearly_price = 2999000, setup_fee = 50000,"
        " razorpay_plan_id = NULL, razorpay_yearly_plan_id = NULL WHERE code = 'PRO'"
    )
    op.execute(
        "UPDATE subscription_plans SET monthly_price = 69900, yearly_price = 699000, setup_fee = 50000,"
        " razorpay_plan_id = NULL, razorpay_yearly_plan_id = NULL WHERE code = 'BASIC'"
    )
