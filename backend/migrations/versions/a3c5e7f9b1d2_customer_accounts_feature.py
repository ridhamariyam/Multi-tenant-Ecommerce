"""Shopper sign-in and accounts start at Growth

Basic stores take guest orders only (optional email, order tracking by
number). Email, Google and phone sign-in, the account pages and the wishlist
need the new ``customer_accounts`` feature, on every plan except Basic.
Existing shopper accounts on Basic stores are kept; they work again if the
brand upgrades.

Revision ID: a3c5e7f9b1d2
Revises: f1b3d5e7a9c2
Create Date: 2026-12-12
"""

from typing import Sequence, Union

from alembic import op

revision: str = "a3c5e7f9b1d2"
down_revision: Union[str, Sequence[str], None] = "f1b3d5e7a9c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "UPDATE subscription_plans SET features = features || '{\"customer_accounts\": false}'::jsonb WHERE code = 'BASIC'"
    )
    op.execute(
        "UPDATE subscription_plans SET features = features || '{\"customer_accounts\": true}'::jsonb WHERE code <> 'BASIC'"
    )


def downgrade() -> None:
    op.execute("UPDATE subscription_plans SET features = features - 'customer_accounts'")
