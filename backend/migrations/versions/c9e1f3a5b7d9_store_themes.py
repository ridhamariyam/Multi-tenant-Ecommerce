"""Store themes as data: published theme, draft and version history per store.

- New tables store_themes (one per brand: published document, optional draft)
  and store_theme_versions (every published document, for restoring).
- stores.theme now names a template: classic, modern, luxe, street, ethnic.
  runway and minimal drew the same luxe storefront and become luxe and modern.
- Every existing store gets its current look as version 1 (source
  "migration"), so nothing changes for shoppers. The documents below are
  frozen copies of app.themes.presets as of this revision: later preset
  changes must not rewrite history.

Downgrade drops the two tables (theme history is lost) and maps templates
back: luxe -> runway, modern -> minimal, ethnic -> classic.

Revision ID: c9e1f3a5b7d9
Revises: b8d0f2a4c6e9
Create Date: 2026-12-07
"""

import json
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c9e1f3a5b7d9"
down_revision: Union[str, Sequence[str], None] = "b8d0f2a4c6e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TEMPLATES = ("classic", "modern", "luxe", "street", "ethnic")
OLD_THEMES = ("classic", "street", "runway", "minimal")
TO_TEMPLATE = {"runway": "luxe", "minimal": "modern"}
BACK = {"luxe": "runway", "modern": "minimal", "ethnic": "classic"}
SOURCES = ("migration", "created", "publish", "template")

# The luxe storefront (classic, modern, luxe): runway lookbook, else product grid.
LOOKBOOK_HOME = {
    "schema_version": 1,
    "tokens": {
        "colors": {
            "background": "#ffffff",
            "surface": "#f6e4cf",
            "text": "#0d133c",
            "muted": "#6b6f86",
            "accent": "#0d133c"
        },
        "fonts": {
            "heading": "Playfair Display",
            "body": "Montserrat"
        },
        "radius": "none",
        "spacing": "regular"
    },
    "sections": [
        {
            "id": "lookbook",
            "type": "lookbook",
            "enabled": True,
            "settings": {
                "layout": "runway"
            }
        },
        {
            "id": "products",
            "type": "product_grid",
            "enabled": True,
            "settings": {
                "heading": None,
                "show_description": True,
                "only_without_lookbook": True
            }
        }
    ]
}

# The Street home, one section per block.
STREET_HOME = {
    "schema_version": 1,
    "tokens": {
        "colors": {
            "background": "#ffffff",
            "surface": "#f3f3f3",
            "text": "#111111",
            "muted": "#737373",
            "accent": "#ff5000"
        },
        "fonts": {
            "heading": "Inter",
            "body": "Inter"
        },
        "radius": "pill",
        "spacing": "compact"
    },
    "sections": [
        {
            "id": "hero",
            "type": "hero",
            "enabled": True,
            "settings": {
                "style": "wordmark",
                "heading": None,
                "show_category_links": True,
                "show_description": True
            }
        },
        {
            "id": "quick-links",
            "type": "quick_links",
            "enabled": True,
            "settings": {
                "label": "Shop by"
            }
        },
        {
            "id": "featured",
            "type": "product_carousel",
            "enabled": True,
            "settings": {
                "title": "Featured",
                "source": "featured",
                "link": "/products",
                "hide_if_same_as_featured": False
            }
        },
        {
            "id": "new-in-banner",
            "type": "text_banner",
            "enabled": True,
            "settings": {
                "title": "New In",
                "subtitle": "The latest from {store}",
                "link": "/products?sort=newest"
            }
        },
        {
            "id": "categories",
            "type": "category_carousel",
            "enabled": True,
            "settings": {
                "title": "Spotlight Categories"
            }
        },
        {
            "id": "new-in",
            "type": "product_carousel",
            "enabled": True,
            "settings": {
                "title": "New In",
                "source": "newest",
                "link": "/products?sort=newest",
                "hide_if_same_as_featured": True
            }
        },
        {
            "id": "banners",
            "type": "banner_grid",
            "enabled": True,
            "settings": {
                "button_label": "Shop Now"
            }
        },
        {
            "id": "prices",
            "type": "price_grid",
            "enabled": True,
            "settings": {
                "title": "Shop by Price"
            }
        },
        {
            "id": "trending",
            "type": "trending_grid",
            "enabled": True,
            "settings": {
                "title": "Trending Now",
                "link_label": "View all"
            }
        },
        {
            "id": "spotlight",
            "type": "featured_product",
            "enabled": True,
            "settings": {
                "eyebrow": "Spotlight",
                "pairs_title": "Complete the look"
            }
        },
        {
            "id": "more",
            "type": "button_row",
            "enabled": True,
            "settings": {
                "buttons": [
                    {
                        "label": "Shop all products",
                        "link": "/products",
                        "style": "dark"
                    },
                    {
                        "label": "Shop new in",
                        "link": "/products?sort=newest",
                        "style": "light"
                    }
                ]
            }
        },
        {
            "id": "services",
            "type": "service_tiles",
            "enabled": True,
            "settings": {}
        }
    ]
}


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _document(template: str) -> dict:
    base = STREET_HOME if template == "street" else LOOKBOOK_HOME
    return {"schema_version": base["schema_version"], "template": template, "tokens": base["tokens"], "sections": base["sections"]}


def upgrade() -> None:
    op.create_table(
        "store_themes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("template", sa.String(length=20), nullable=False),
        sa.Column("published", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("published_version", sa.Integer(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("draft", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("draft_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("draft_updated_by_user_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(_in("template", TEMPLATES), name=op.f("ck_store_themes_template_valid")),
        sa.CheckConstraint("published_version > 0", name=op.f("ck_store_themes_published_version_valid")),
        sa.CheckConstraint("(draft IS NULL) = (draft_updated_at IS NULL)", name=op.f("ck_store_themes_draft_has_timestamp")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name=op.f("fk_store_themes_tenant_id_tenants"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["draft_updated_by_user_id"], ["users.id"],
            name=op.f("fk_store_themes_draft_updated_by_user_id_users"), ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_store_themes")),
        sa.UniqueConstraint("tenant_id", name="uq_store_themes_tenant"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_store_themes_tenant_id_id"),
    )
    op.create_table(
        "store_theme_versions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("template", sa.String(length=20), nullable=False),
        sa.Column("document", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("created_by_user_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(_in("template", TEMPLATES), name=op.f("ck_store_theme_versions_template_valid")),
        sa.CheckConstraint(_in("source", SOURCES), name=op.f("ck_store_theme_versions_source_valid")),
        sa.CheckConstraint("version > 0", name=op.f("ck_store_theme_versions_version_valid")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], name=op.f("fk_store_theme_versions_tenant_id_tenants"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["store_themes.tenant_id"],
            name="fk_store_theme_versions_tenant_store_themes", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["users.id"],
            name=op.f("fk_store_theme_versions_created_by_user_id_users"), ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_store_theme_versions")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_store_theme_versions_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "version", name="uq_store_theme_versions_tenant_version"),
    )
    op.create_index("ix_store_theme_versions_tenant_created", "store_theme_versions", ["tenant_id", "created_at"])

    op.drop_constraint(op.f("ck_stores_theme_valid"), "stores", type_="check")
    for old, new in TO_TEMPLATE.items():
        op.execute(sa.text("UPDATE stores SET theme = :new WHERE theme = :old").bindparams(new=new, old=old))
    op.create_check_constraint(op.f("ck_stores_theme_valid"), "stores", _in("theme", TEMPLATES))

    bind = op.get_bind()
    for template in TEMPLATES:
        document = json.dumps(_document(template))
        params = {"template": template, "document": document}
        bind.execute(
            sa.text(
                "INSERT INTO store_themes (id, tenant_id, template, published, published_version, published_at) "
                "SELECT gen_random_uuid(), tenant_id, CAST(:template AS varchar), CAST(:document AS jsonb), 1, now() "
                "FROM stores WHERE theme = CAST(:template AS varchar)"
            ),
            params,
        )
        bind.execute(
            sa.text(
                "INSERT INTO store_theme_versions (id, tenant_id, version, template, document, source, created_at) "
                "SELECT gen_random_uuid(), tenant_id, 1, CAST(:template AS varchar), CAST(:document AS jsonb), 'migration', now() "
                "FROM stores WHERE theme = CAST(:template AS varchar)"
            ),
            params,
        )


def downgrade() -> None:
    op.drop_index("ix_store_theme_versions_tenant_created", table_name="store_theme_versions")
    op.drop_table("store_theme_versions")
    op.drop_table("store_themes")

    op.drop_constraint(op.f("ck_stores_theme_valid"), "stores", type_="check")
    for new, old in BACK.items():
        op.execute(sa.text("UPDATE stores SET theme = :old WHERE theme = :new").bindparams(old=old, new=new))
    op.create_check_constraint(op.f("ck_stores_theme_valid"), "stores", _in("theme", OLD_THEMES))
