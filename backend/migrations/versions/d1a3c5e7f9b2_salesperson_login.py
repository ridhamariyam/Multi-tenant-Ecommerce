"""Salespeople can sign in: an email and a link to a merchant account (their dashboard login).

Revision ID: d1a3c5e7f9b2
Revises: c9f1b3d5e7a0
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "d1a3c5e7f9b2"
down_revision = "c9f1b3d5e7a0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("salespeople", sa.Column("email", sa.String(255), nullable=True))
    op.add_column(
        "salespeople",
        sa.Column(
            "account_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchant_accounts.id", ondelete="SET NULL", name="fk_salespeople_account_id"), nullable=True,
        ),  # fmt: skip
    )
    op.create_unique_constraint("uq_salespeople_email", "salespeople", ["email"])
    op.create_unique_constraint("uq_salespeople_account_id", "salespeople", ["account_id"])


def downgrade() -> None:
    op.drop_constraint("uq_salespeople_account_id", "salespeople", type_="unique")
    op.drop_constraint("uq_salespeople_email", "salespeople", type_="unique")
    op.drop_constraint("fk_salespeople_account_id", "salespeople", type_="foreignkey")
    op.drop_column("salespeople", "account_id")
    op.drop_column("salespeople", "email")
