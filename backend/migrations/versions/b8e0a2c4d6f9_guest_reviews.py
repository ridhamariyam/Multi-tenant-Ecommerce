"""Guest reviews: a shopper can review a product without an account.

- reviews.author_name: the name a guest gives with the review (accounts keep showing the account's name).
  Guest reviews have no user_id; the (tenant, user, product) unique key allows any number of NULL authors.

Additive: the previous release ignores the column. Downgrade drops it.

Revision ID: b8e0a2c4d6f9
Revises: a7d9f1b3c5e8
Create Date: 2026-12-20
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b8e0a2c4d6f9"
down_revision: Union[str, Sequence[str], None] = "a7d9f1b3c5e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("reviews", sa.Column("author_name", sa.String(length=80), nullable=True))


def downgrade() -> None:
    op.drop_column("reviews", "author_name")
