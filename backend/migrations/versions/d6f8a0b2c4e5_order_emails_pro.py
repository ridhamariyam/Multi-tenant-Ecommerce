"""Order confirmation emails to shoppers are a Pro tool

Adds the order_emails feature: on for Pro, Custom, Growth (retired) and
Platform, and on every Custom quote; off on Basic.

Revision ID: d6f8a0b2c4e5
Revises: d6f8a0b2c4e7
Create Date: 2026-12-19
"""

from typing import Sequence, Union

from alembic import op

revision: str = "d6f8a0b2c4e5"
down_revision: Union[str, Sequence[str], None] = "d6f8a0b2c4e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "UPDATE subscription_plans SET features = COALESCE(features, '{}'::jsonb)"
        " || jsonb_build_object('order_emails', code <> 'BASIC')"
    )
    op.execute(
        "UPDATE custom_plan_terms SET features = COALESCE(features, '{}'::jsonb)"
        " || jsonb_build_object('order_emails', true)"
    )


def downgrade() -> None:
    op.execute("UPDATE subscription_plans SET features = features - 'order_emails'")
    op.execute("UPDATE custom_plan_terms SET features = features - 'order_emails'")
