"""Five more store templates for Pro: sol, loom, gallery, rive and swell

Widens the template checks on stores, store_themes and store_theme_versions.
Downgrade moves any store on a new template back to Pulse (its old versions
stay in history but the checks narrow again, so they are moved too).

Revision ID: a7c9e1f3b5d8
Revises: f6b8d0e2a4c7
Create Date: 2026-12-12
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a7c9e1f3b5d8"
down_revision: str | Sequence[str] | None = "f6b8d0e2a4c7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = ("classic", "pulse")
NEW = OLD + ("sol", "loom", "gallery", "rive", "swell")
RETIRED = ("modern", "luxe", "street", "ethnic")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _checks(templates: tuple[str, ...]) -> None:
    op.drop_constraint("theme_valid", "stores", type_="check")
    op.drop_constraint("template_valid", "store_themes", type_="check")
    op.drop_constraint("template_valid", "store_theme_versions", type_="check")
    op.create_check_constraint("theme_valid", "stores", _in("theme", templates))
    op.create_check_constraint("template_valid", "store_themes", _in("template", templates))
    op.create_check_constraint("template_valid", "store_theme_versions", _in("template", templates + RETIRED))


def upgrade() -> None:
    _checks(NEW)


def downgrade() -> None:
    added = "(" + ", ".join(f"'{t}'" for t in NEW if t not in OLD) + ")"
    op.execute(f"UPDATE stores SET theme = 'pulse' WHERE theme IN {added}")
    op.execute(f"UPDATE store_themes SET template = 'pulse' WHERE template IN {added}")
    op.execute(f"UPDATE store_theme_versions SET template = 'pulse' WHERE template IN {added}")
    _checks(OLD)
