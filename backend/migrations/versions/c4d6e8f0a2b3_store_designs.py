"""Store designs: a Classic store's own header, home and footer content (draft and published)

Revision ID: c4d6e8f0a2b3
Revises: d6f8a0b2c4e5
Create Date: 2026-12-15
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c4d6e8f0a2b3"
down_revision: Union[str, Sequence[str], None] = "d6f8a0b2c4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "store_designs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("published", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("draft", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("draft_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_by_user_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("(draft IS NULL) = (draft_updated_at IS NULL)", name=op.f("ck_store_designs_draft_has_timestamp")),
        sa.CheckConstraint("(published IS NULL) = (published_at IS NULL)", name=op.f("ck_store_designs_published_has_timestamp")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name=op.f("fk_store_designs_tenant_id_tenants"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], name=op.f("fk_store_designs_updated_by_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_store_designs")),
        sa.UniqueConstraint("tenant_id", name="uq_store_designs_tenant"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_store_designs_tenant_id_id"),
    )


def downgrade() -> None:
    op.drop_table("store_designs")
