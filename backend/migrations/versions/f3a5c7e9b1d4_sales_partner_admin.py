"""Salesperson details (city, address, payout details, notes, own commission) and team-added partners.

A partner the team adds has no accepted terms yet: they accept them on the
set-password link, so partners.terms_accepted_at may now be empty.

Revision ID: f3a5c7e9b1d4
Revises: 1904312934aa
"""

import sqlalchemy as sa
from alembic import op

revision = "f3a5c7e9b1d4"
down_revision = "1904312934aa"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("salespeople", sa.Column("city", sa.String(80), nullable=True))
    op.add_column("salespeople", sa.Column("address", sa.Text(), nullable=True))
    op.add_column("salespeople", sa.Column("upi_id", sa.String(100), nullable=True))
    op.add_column("salespeople", sa.Column("bank_holder_name", sa.String(120), nullable=True))
    op.add_column("salespeople", sa.Column("bank_account_encrypted", sa.Text(), nullable=True))
    op.add_column("salespeople", sa.Column("bank_ifsc", sa.String(11), nullable=True))
    op.add_column("salespeople", sa.Column("notes", sa.Text(), nullable=True))
    op.add_column("salespeople", sa.Column("commission_amount", sa.Integer(), nullable=True))
    op.alter_column("partners", "terms_accepted_at", nullable=True)


def downgrade() -> None:
    # Team-added partners who never accepted the terms count as accepting now; downgrade only if that is right.
    op.execute("UPDATE partners SET terms_accepted_at = created_at WHERE terms_accepted_at IS NULL")
    op.alter_column("partners", "terms_accepted_at", nullable=False)
    for column in ("commission_amount", "notes", "bank_ifsc", "bank_account_encrypted", "bank_holder_name", "upi_id", "address", "city"):
        op.drop_column("salespeople", column)
