"""Guest reviews need an email and a phone number (seen only by the store, never on the store).

- reviews.author_email, reviews.author_phone: given with a guest review; NULL for account reviews.

Additive: the previous release ignores the columns. Downgrade drops them.

Revision ID: c9f1b3d5e7a0
Revises: b8e0a2c4d6f9
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c9f1b3d5e7a0"
down_revision: str | Sequence[str] | None = "b8e0a2c4d6f9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("reviews", sa.Column("author_email", sa.String(length=255), nullable=True))
    op.add_column("reviews", sa.Column("author_phone", sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column("reviews", "author_phone")
    op.drop_column("reviews", "author_email")
