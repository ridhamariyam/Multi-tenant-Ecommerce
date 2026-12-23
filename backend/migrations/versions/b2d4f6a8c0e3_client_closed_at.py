"""Clients the team has closed: tenants.closed_at

Revision ID: b2d4f6a8c0e3
Revises: d0f2b4c6e8a1
Create Date: 2026-12-23 22:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "b2d4f6a8c0e3"
down_revision: Union[str, Sequence[str], None] = "d0f2b4c6e8a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("tenants", sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("tenants", "closed_at")
