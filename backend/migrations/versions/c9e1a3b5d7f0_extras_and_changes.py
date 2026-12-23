"""Extras on the plan's bill, and changes to an automatic payment.

New columns only, empty or 0 for every existing row. The previous release ignores them.

Revision ID: c9e1a3b5d7f0
Revises: b8d0f2a4c6e7
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c9e1a3b5d7f0"
down_revision: Union[str, Sequence[str], None] = "b8d0f2a4c6e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

WHEN = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.add_column("store_addons", sa.Column("paid_from", WHEN, nullable=True))
    op.add_column("store_addons", sa.Column("paid_until", WHEN, nullable=True))
    op.add_column("store_addons", sa.Column("next_quantity", sa.Integer(), nullable=True))
    op.add_column("subscription_checkouts", sa.Column("change", postgresql.JSONB(), nullable=True))
    op.add_column("subscription_checkouts", sa.Column("pay_now", sa.Integer(), server_default=sa.text("0"), nullable=False))
    op.add_column("subscription_checkouts", sa.Column("paid_now_reference", sa.String(100), nullable=True))


def downgrade() -> None:
    for column in ("paid_now_reference", "pay_now", "change"):
        op.drop_column("subscription_checkouts", column)
    for column in ("next_quantity", "paid_until", "paid_from"):
        op.drop_column("store_addons", column)
