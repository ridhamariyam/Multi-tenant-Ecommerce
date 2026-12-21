"""Per-store limit overrides (e.g. one client gets 100 products on its plan).

Revision ID: e2b4d6f8a1c3
Revises: f3a5c7e9b1d4
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e2b4d6f8a1c3"
down_revision = "f3a5c7e9b1d4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "brand_subscriptions",
        sa.Column("limit_overrides", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'")),
    )


def downgrade() -> None:
    op.drop_column("brand_subscriptions", "limit_overrides")
