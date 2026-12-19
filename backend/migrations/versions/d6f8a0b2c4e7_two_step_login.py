"""Two-step login (authenticator app codes) for super admins

Three nullable columns on merchant_accounts: the encrypted app secret, when
two-step login was turned on, and the last code step used (no replays).
Nothing changes for existing accounts: two-step stays off until turned on.

Revision ID: d6f8a0b2c4e7
Revises: c4e6a8b0d2f1
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d6f8a0b2c4e7"
down_revision: str | Sequence[str] | None = "c4e6a8b0d2f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("merchant_accounts", sa.Column("totp_secret", sa.Text(), nullable=True))
    op.add_column(
        "merchant_accounts", sa.Column("totp_enabled_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("merchant_accounts", sa.Column("totp_last_step", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("merchant_accounts", "totp_last_step")
    op.drop_column("merchant_accounts", "totp_enabled_at")
    op.drop_column("merchant_accounts", "totp_secret")
