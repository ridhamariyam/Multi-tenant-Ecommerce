"""GST registered: off by default

gst_settings.gst_enabled is now the store's "GST registered" switch: on adds GST
at checkout and requires an HSN code on every item; off charges no GST. A store
with no gst_settings row is not registered (the code no longer assumes GST on).

Only the column default changes. Existing rows keep their value, so a store
that charges GST today still does; a store that should not (e.g. Camaleon) is
switched off in its settings.

Revision ID: a1c3e5f7b9d2
Revises: b9e3d5f7a1c2
Create Date: 2026-12-18
"""

from typing import Sequence, Union

from alembic import op

revision: str = "a1c3e5f7b9d2"
down_revision: Union[str, Sequence[str], None] = "b9e3d5f7a1c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE gst_settings ALTER COLUMN gst_enabled SET DEFAULT false")


def downgrade() -> None:
    op.execute("ALTER TABLE gst_settings ALTER COLUMN gst_enabled SET DEFAULT true")
