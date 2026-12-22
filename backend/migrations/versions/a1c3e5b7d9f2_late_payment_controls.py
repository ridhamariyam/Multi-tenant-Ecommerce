"""Late payment controls per store: extra days, and never pause automatically.

Revision ID: a1c3e5b7d9f2
Revises: e2b4d6f8a1c3
"""

import sqlalchemy as sa
from alembic import op

revision = "a1c3e5b7d9f2"
down_revision = "e2b4d6f8a1c3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("brand_subscriptions", sa.Column("grace_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "brand_subscriptions",
        sa.Column("never_auto_pause", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("brand_subscriptions", "never_auto_pause")
    op.drop_column("brand_subscriptions", "grace_until")
