"""Plan features (22 Dec 2026): coupons on Basic too; the product feed is no longer part of Pro.

The feed becomes an extra, hidden until extras can be billed (FEATURE_PAID_EXTRAS).
Store Pixel, Analytics and lookbooks are off in the code for every plan
(NEVER_FEATURES), so their stored switches, IDs and looks are left as they are.
Each store's own switches (feature_overrides) and Custom quotes are not touched.

Revision ID: c5e7a9b1d3f6
Revises: b3d5f7a9c1e4
"""

from typing import Sequence, Union

from alembic import op

revision: str = "c5e7a9b1d3f6"
down_revision: Union[str, Sequence[str], None] = "b3d5f7a9c1e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _set(feature: str, on: bool, codes: str) -> None:
    value = "true" if on else "false"
    op.execute(
        f"UPDATE subscription_plans SET features = jsonb_set(features, '{{{feature}}}', '{value}'::jsonb) WHERE code IN ({codes})"
    )


def upgrade() -> None:
    _set("coupons", True, "'BASIC'")
    _set("product_feed", False, "'GROWTH', 'PRO', 'CUSTOM'")


def downgrade() -> None:
    _set("product_feed", True, "'GROWTH', 'PRO', 'CUSTOM'")
    _set("coupons", False, "'BASIC'")
