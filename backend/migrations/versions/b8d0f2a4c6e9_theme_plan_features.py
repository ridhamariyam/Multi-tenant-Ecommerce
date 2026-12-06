"""Plan features for templates, the theme editor and support; Classic theme.

- stores.theme gains "classic", the Basic plan's fixed template and the new
  default. Existing stores keep the theme they have.
- Plan feature maps gain theme_templates_all, theme_editor (Growth and above),
  theme_advanced_sections, theme_custom_css and priority_support (Pro and
  above). Basic loses custom_domains: a Basic brand that already has a domain
  keeps it (only adding one is refused). Custom quotes get the new features.

Only feature keys and one allowed theme value change; nothing is deleted.
Downgrade removes the new keys, gives Basic custom_domains back and moves
classic stores to street (the previous default).

Revision ID: b8d0f2a4c6e9
Revises: a7c9e1f3b5d7
Create Date: 2026-12-06
"""

import json
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b8d0f2a4c6e9"
down_revision: Union[str, Sequence[str], None] = "a7c9e1f3b5d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

GROWTH_UP = ("theme_templates_all", "theme_editor")
PRO_UP = ("theme_advanced_sections", "theme_custom_css", "priority_support")
NEW = GROWTH_UP + PRO_UP

# code -> the new keys it gets (missing codes, e.g. retired plans, get them all off).
ON = {"BASIC": (), "GROWTH": GROWTH_UP, "PRO": NEW, "CUSTOM": NEW, "PLATFORM": NEW}


def _merge(table: str, values: dict, where: str = "", params: dict | None = None) -> None:
    op.get_bind().execute(
        sa.text(f"UPDATE {table} SET features = features || CAST(:new AS jsonb) {where}"),
        {"new": json.dumps(values), **(params or {})},
    )


def upgrade() -> None:
    op.drop_constraint(op.f("ck_stores_theme_valid"), "stores", type_="check")
    op.create_check_constraint(
        op.f("ck_stores_theme_valid"), "stores", "theme IN ('classic', 'street', 'runway', 'minimal')"
    )
    op.alter_column("stores", "theme", server_default=sa.text("'classic'"))

    _merge("subscription_plans", {k: False for k in NEW}, "WHERE NOT (code = ANY(CAST(:codes AS text[])))", {"codes": list(ON)})
    for code, on in ON.items():
        values = {k: k in on for k in NEW}
        if code == "BASIC":
            values["custom_domains"] = False
        _merge("subscription_plans", values, "WHERE code = :code", {"code": code})
    _merge("custom_plan_terms", {k: True for k in NEW})


def downgrade() -> None:
    for table in ("subscription_plans", "custom_plan_terms"):
        op.get_bind().execute(sa.text(f"UPDATE {table} SET features = features - CAST(:keys AS text[])"), {"keys": list(NEW)})
    _merge("subscription_plans", {"custom_domains": True}, "WHERE code = :code", {"code": "BASIC"})

    op.execute("UPDATE stores SET theme = 'street' WHERE theme = 'classic'")
    op.alter_column("stores", "theme", server_default=sa.text("'street'"))
    op.drop_constraint(op.f("ck_stores_theme_valid"), "stores", type_="check")
    op.create_check_constraint(
        op.f("ck_stores_theme_valid"), "stores", "theme IN ('runway', 'minimal', 'street')"
    )
