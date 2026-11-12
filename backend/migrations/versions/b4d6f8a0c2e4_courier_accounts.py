"""Each brand's own Shiprocket API user (encrypted) and webhook token.

Additive: older code ignores the table.

Revision ID: b4d6f8a0c2e4
Revises: a1b3c5d7e9f2
Create Date: 2026-11-12

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b4d6f8a0c2e4"
down_revision: Union[str, Sequence[str], None] = "a1b3c5d7e9f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "courier_accounts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_courier_accounts"),
        sa.Column(
            "tenant_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_courier_accounts_tenant_id_tenants", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(20), nullable=False, server_default="SHIPROCKET"),
        sa.Column("api_email", sa.String(255), nullable=False),
        sa.Column("api_password_encrypted", sa.String(500), nullable=False),
        sa.Column("webhook_token_encrypted", sa.String(500), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_by_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", name="fk_courier_accounts_updated_by_users", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("tenant_id", name="uq_courier_accounts_tenant_id"),
    )


def downgrade() -> None:
    op.drop_table("courier_accounts")
