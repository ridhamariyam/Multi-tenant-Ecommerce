"""Only Basic on sale; Pro drops the features that don't work live yet

- Pro: is_public false (no self-serve checkout or sign-up; existing Pro
  stores keep their plan), 0 messages and 0 AI images/credits a month.
- Pro no longer includes ai_chat (not built), ai_studio and shiprocket
  (parked behind FEATURE_* flags), phone_otp (MSG91 not configured) and
  sheets_export (no Google service account). See
  app.subscriptions.constants.COMING_SOON_FEATURES.
- Growth, Custom and Platform are unchanged.

Revision ID: b9e3d5f7a1c2
Revises: 3f1d6b2e9a40
Create Date: 2026-12-12
"""

from typing import Sequence, Union

from alembic import op

revision: str = "b9e3d5f7a1c2"
down_revision: Union[str, Sequence[str], None] = "3f1d6b2e9a40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COMING_SOON = ("ai_chat", "ai_studio", "shiprocket", "phone_otp", "sheets_export")


def _features(value: str) -> str:
    pairs = ", ".join(f"'{key}', {value}" for key in COMING_SOON)
    return f"features = features || jsonb_build_object({pairs})"


def upgrade() -> None:
    op.execute(
        "UPDATE subscription_plans SET is_public = false, monthly_message_quota = 0, monthly_ai_images = 0,"
        f" monthly_ai_credits = 0, {_features('false')} WHERE code = 'PRO'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE subscription_plans SET is_public = true, monthly_message_quota = 2000, monthly_ai_images = 50,"
        f" monthly_ai_credits = 250, {_features('true')} WHERE code = 'PRO'"
    )
