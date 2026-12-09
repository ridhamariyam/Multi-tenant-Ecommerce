"""Basic plan: no lookbooks

Lookbooks start at Growth. The Basic row loses the ``lookbooks`` feature and
its published-lookbook limit becomes 0. Basic brands' looks are kept (drafts
and published alike); the storefront just stops showing them, and they come
back if the brand upgrades.

Revision ID: f1b3d5e7a9c2
Revises: e2a4c6e8f0b1
Create Date: 2026-12-09
"""

from typing import Sequence, Union

from alembic import op

revision: str = "f1b3d5e7a9c2"
down_revision: Union[str, Sequence[str], None] = "e2a4c6e8f0b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "UPDATE subscription_plans"
        " SET features = features || '{\"lookbooks\": false}'::jsonb, published_look_limit = 0"
        " WHERE code = 'BASIC'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE subscription_plans"
        " SET features = features || '{\"lookbooks\": true}'::jsonb, published_look_limit = 2"
        " WHERE code = 'BASIC'"
    )
