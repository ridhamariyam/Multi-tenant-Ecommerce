"""Store theme "street", the default for new stores.

New brands start on the Basic plan, so "street" is that plan's default look.
Existing stores keep their theme; only the allowed values and the column
default change.

Revision ID: a7c9e1f3b5d7
Revises: f2b4d6e8a0c3
Create Date: 2026-11-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c9e1f3b5d7"
down_revision: str | Sequence[str] | None = "f2b4d6e8a0c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_stores_theme_valid"), "stores", type_="check")
    op.create_check_constraint(
        op.f("ck_stores_theme_valid"), "stores", "theme IN ('runway', 'minimal', 'street')"
    )
    op.alter_column("stores", "theme", server_default=sa.text("'street'"))


def downgrade() -> None:
    op.execute("UPDATE stores SET theme = 'runway' WHERE theme = 'street'")
    op.alter_column("stores", "theme", server_default=sa.text("'runway'"))
    op.drop_constraint(op.f("ck_stores_theme_valid"), "stores", type_="check")
    op.create_check_constraint(
        op.f("ck_stores_theme_valid"), "stores", "theme IN ('runway', 'minimal')"
    )
