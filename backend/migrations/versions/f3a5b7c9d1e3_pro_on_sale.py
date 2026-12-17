"""Put Pro on sale: listed on the pricing page and offered as the upgrade from Basic.

Ads tracking and the abandoned cart list are built and tested, which is when
the owner asked for Pro to go on sale. Only the plan's is_public flag changes;
downgrade hides it again.

Revision ID: f3a5b7c9d1e3
Revises: e2f4a6b8c0d2
Create Date: 2026-12-17
"""

from typing import Sequence, Union

from alembic import op

revision: str = "f3a5b7c9d1e3"
down_revision: Union[str, Sequence[str], None] = "e2f4a6b8c0d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE subscription_plans SET is_public = true WHERE code = 'PRO'")


def downgrade() -> None:
    op.execute("UPDATE subscription_plans SET is_public = false WHERE code = 'PRO'")
