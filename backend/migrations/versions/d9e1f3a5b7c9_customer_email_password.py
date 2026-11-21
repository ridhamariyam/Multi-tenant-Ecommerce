"""Customer email + password sign-up: passwords on customer rows, single-use links.

- users.password_matches_role is relaxed: staff still need a password, and a
  customer may now have one (email sign-up). users.email_verified_at added.
- customer_auth_tokens: tenant-owned, keyed (tenant_id, id), FK (tenant_id,
  user_id) -> users; only SHA-256 hashes of the emailed tokens are stored.

Additive on upgrade. Downgrade removes customer passwords (those customers
can still sign in with Google or reset nothing: email sign-in no longer
exists in the old code) before restoring the old constraint, and drops the
token table.

Revision ID: d9e1f3a5b7c9
Revises: c7e9a1b3d5f7
Create Date: 2026-11-21
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d9e1f3a5b7c9"
down_revision: Union[str, Sequence[str], None] = "c7e9a1b3d5f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_users_password_matches_role"), "users", type_="check")
    op.create_check_constraint(
        op.f("ck_users_password_matches_role"), "users", "role = 'CUSTOMER' OR password_hash IS NOT NULL"
    )
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "customer_auth_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "tenant_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", name="fk_customer_auth_tokens_tenant_id_tenants", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("purpose", sa.String(20), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id", name="pk_customer_auth_tokens"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_customer_auth_tokens_tenant_id_id"),
        sa.UniqueConstraint("token_hash", name="uq_customer_auth_tokens_token_hash"),
        sa.CheckConstraint("purpose IN ('VERIFY_EMAIL', 'RESET_PASSWORD')", name=op.f("ck_customer_auth_tokens_purpose_valid")),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id"], ["users.tenant_id", "users.id"],
            name="fk_customer_auth_tokens_tenant_user", ondelete="CASCADE",
        ),
    )
    op.create_index("ix_customer_auth_tokens_tenant_user", "customer_auth_tokens", ["tenant_id", "user_id"])


def downgrade() -> None:
    op.drop_index("ix_customer_auth_tokens_tenant_user", table_name="customer_auth_tokens")
    op.drop_table("customer_auth_tokens")
    op.drop_column("users", "email_verified_at")
    conn = op.get_bind()
    # The old rule (customers never have a password) must hold again.
    conn.execute(sa.text("UPDATE users SET password_hash = NULL WHERE role = 'CUSTOMER'"))
    conn.execute(sa.text("DELETE FROM user_identities WHERE provider = 'PASSWORD'"))
    op.drop_constraint(op.f("ck_users_password_matches_role"), "users", type_="check")
    op.create_check_constraint(
        op.f("ck_users_password_matches_role"), "users", "(role = 'CUSTOMER') = (password_hash IS NULL)"
    )
