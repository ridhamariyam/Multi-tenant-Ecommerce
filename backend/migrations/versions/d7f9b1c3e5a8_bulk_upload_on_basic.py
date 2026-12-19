"""Bulk product upload on every plan

Bulk upload from Excel/CSV moves from Pro-only to Basic (and so to Pro, which
has everything in Basic). The Basic row gains the ``bulk_upload`` feature.
Custom clients keep whatever their own terms say.

Revision ID: d7f9b1c3e5a8
Revises: c4d6e8f0a2b3
Create Date: 2026-12-19
"""

from typing import Sequence, Union

from alembic import op

revision: str = "d7f9b1c3e5a8"
down_revision: Union[str, Sequence[str], None] = "c4d6e8f0a2b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "UPDATE subscription_plans SET features = features || '{\"bulk_upload\": true}'::jsonb WHERE code = 'BASIC'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE subscription_plans SET features = features || '{\"bulk_upload\": false}'::jsonb WHERE code = 'BASIC'"
    )
