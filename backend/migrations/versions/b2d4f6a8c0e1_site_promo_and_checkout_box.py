"""Site settings: promo bar messages and the checkout box

Two nullable JSON columns on cms_site_settings, so a store edits them from its
dashboard instead of its code template:

- announcement_messages: [{"text", "link"}], the promo bar, each message with its own link;
- checkout_promises: [{"icon", "title", "text"}], the lines beside the order summary.

NULL means not set: the storefront keeps what it shows today.

Also stores.design_managed: the store's design (home, menu, header logo) comes
from a code template the Ecommee team maintains, so the dashboard shows a note
instead of design controls that would change nothing. On for Camaleon Payyans
(subdomain camaleonpayyans), the one client store with a template today.

Revision ID: b2d4f6a8c0e1
Revises: a1c3e5f7b9d2
Create Date: 2026-12-18
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b2d4f6a8c0e1"
down_revision: Union[str, Sequence[str], None] = "a1c3e5f7b9d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "cms_site_settings", sa.Column("announcement_messages", postgresql.JSONB(), nullable=True)
    )
    op.add_column(
        "cms_site_settings", sa.Column("checkout_promises", postgresql.JSONB(), nullable=True)
    )
    op.add_column(
        "stores",
        sa.Column("design_managed", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute("UPDATE stores SET design_managed = true WHERE subdomain = 'camaleonpayyans'")


def downgrade() -> None:
    op.drop_column("stores", "design_managed")
    op.drop_column("cms_site_settings", "checkout_promises")
    op.drop_column("cms_site_settings", "announcement_messages")
