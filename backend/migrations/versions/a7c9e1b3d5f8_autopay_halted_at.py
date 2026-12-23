"""When Razorpay stopped retrying a failed automatic payment, so the client can be asked to pay.

One empty column: the previous release ignores it. Downgrade drops it.

Revision ID: a7c9e1b3d5f8
Revises: f4a6c8e0b2d5
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a7c9e1b3d5f8"
down_revision: Union[str, Sequence[str], None] = "f4a6c8e0b2d5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("brand_subscriptions", sa.Column("autopay_halted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("brand_subscriptions", "autopay_halted_at")
