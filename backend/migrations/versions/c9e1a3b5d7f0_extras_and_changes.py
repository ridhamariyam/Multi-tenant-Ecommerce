"""Extras on the plan's bill, changes to an automatic payment, own-domain expiry and privately built templates.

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
    op.add_column("client_links", sa.Column("extras", postgresql.JSONB(), server_default=sa.text("'{}'"), nullable=False))
    op.add_column("tenant_domains", sa.Column("expires_at", WHEN, nullable=True))
    op.add_column("tenant_domains", sa.Column("expiry_source", sa.String(10), nullable=True))
    op.add_column("tenant_domains", sa.Column("expiry_checked_at", WHEN, nullable=True))
    op.add_column("store_themes", sa.Column("private_build", postgresql.JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("store_themes", "private_build")
    for column in ("expiry_checked_at", "expiry_source", "expires_at"):
        op.drop_column("tenant_domains", column)
    op.drop_column("client_links", "extras")
    for column in ("paid_now_reference", "pay_now", "change"):
        op.drop_column("subscription_checkouts", column)
    for column in ("next_quantity", "paid_until", "paid_from"):
        op.drop_column("store_addons", column)
