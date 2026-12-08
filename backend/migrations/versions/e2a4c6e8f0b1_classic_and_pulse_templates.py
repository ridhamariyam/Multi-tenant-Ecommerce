"""Classic and Pulse: the two templates, Ecomme's own designs (theme schema 2).

- Templates are now classic and pulse. street becomes pulse; modern, luxe and
  ethnic (and the legacy runway/minimal names) become classic.
- Every store gets its template's schema-2 preset as a new published version
  (source "migration"). Earlier versions stay in store_theme_versions, so
  history is kept (their template names stay valid there); they can't be
  restored because their sections no longer exist. Drafts on schema 1 are
  cleared: the editor can't open them.
- cms_site_settings gains the announcement bar (text and link).

The documents below are frozen copies of app.themes.presets as of this
revision: later preset changes must not rewrite history.

Downgrade: removes every schema-2 version, republishes each store's latest
remaining (schema 1) version, and drops theme rows that have none (the old
code recreates them from its presets on first use). Stores map back
pulse -> street. The announcement columns are dropped.

Revision ID: e2a4c6e8f0b1
Revises: d0f2a4b6c8e1
Create Date: 2026-12-08
"""

import json
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e2a4c6e8f0b1"
down_revision: Union[str, Sequence[str], None] = "d0f2a4b6c8e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TEMPLATES = ("classic", "pulse")
OLD_TEMPLATES = ("classic", "modern", "luxe", "street", "ethnic")
HISTORY_TEMPLATES = TEMPLATES + ("modern", "luxe", "street", "ethnic")
TO_NEW = {"street": "pulse"}  # everything else -> classic
OLD_SOURCES = ("migration", "created", "publish", "template")
SOURCES = OLD_SOURCES + ("operator",)

PRESETS = {'classic': {'schema_version': 2,
             'template': 'classic',
             'tokens': {'colors': {'background': '#fbf7f0',
                                   'surface': '#f1e7d6',
                                   'text': '#2a1d18',
                                   'muted': '#7a6a5e',
                                   'accent': '#7b2331'},
                        'fonts': {'heading': 'Playfair Display', 'body': 'Inter'},
                        'radius': 'small',
                        'spacing': 'airy'},
             'sections': [{'id': 'hero',
                           'enabled': True,
                           'type': 'hero_slider',
                           'settings': {'height': 'tall', 'autoplay': True, 'button_label': 'Shop now'}},
                          {'id': 'categories',
                           'enabled': True,
                           'type': 'category_grid',
                           'settings': {'title': 'Shop by category', 'style': 'tiles', 'limit': 6}},
                          {'id': 'featured',
                           'enabled': True,
                           'type': 'product_rail',
                           'settings': {'title': 'Featured',
                                        'source': 'featured',
                                        'layout': 'grid',
                                        'limit': 8,
                                        'link': '/products'}},
                          {'id': 'lookbook',
                           'enabled': True,
                           'type': 'lookbook',
                           'settings': {'title': 'Shop the look', 'limit': 3}},
                          {'id': 'new-arrivals',
                           'enabled': True,
                           'type': 'product_rail',
                           'settings': {'title': 'New arrivals',
                                        'source': 'newest',
                                        'layout': 'carousel',
                                        'limit': 12,
                                        'link': '/products?sort=newest'}},
                          {'id': 'testimonials',
                           'enabled': True,
                           'type': 'testimonials',
                           'settings': {'title': 'What our customers say', 'limit': 3}},
                          {'id': 'instagram',
                           'enabled': True,
                           'type': 'instagram',
                           'settings': {'title': 'Follow us on Instagram',
                                        'text': 'New arrivals and styling ideas, every week.'}},
                          {'id': 'trust',
                           'enabled': True,
                           'type': 'trust_badges',
                           'settings': {'items': [{'icon': 'cod',
                                                   'title': 'Cash on delivery',
                                                   'text': 'Pay when your order arrives'},
                                                  {'icon': 'secure',
                                                   'title': 'Secure checkout',
                                                   'text': 'Your details stay private'},
                                                  {'icon': 'shipping',
                                                   'title': 'Ships across India',
                                                   'text': 'Tracked to your door'},
                                                  {'icon': 'whatsapp',
                                                   'title': 'Help on WhatsApp',
                                                   'text': 'Talk to the store directly'}]}}]},
 'pulse': {'schema_version': 2,
           'template': 'pulse',
           'tokens': {'colors': {'background': '#ffffff',
                                 'surface': '#f2f3f7',
                                 'text': '#0f1115',
                                 'muted': '#626875',
                                 'accent': '#2f54eb'},
                      'fonts': {'heading': 'Inter', 'body': 'Inter'},
                      'radius': 'large',
                      'spacing': 'compact'},
           'sections': [{'id': 'hero',
                         'enabled': True,
                         'type': 'hero_slider',
                         'settings': {'height': 'short', 'autoplay': True, 'button_label': 'Shop the drop'}},
                        {'id': 'categories',
                         'enabled': True,
                         'type': 'category_grid',
                         'settings': {'title': 'Browse', 'style': 'circles', 'limit': 10}},
                        {'id': 'new-in',
                         'enabled': True,
                         'type': 'product_rail',
                         'settings': {'title': 'Just in',
                                      'source': 'newest',
                                      'layout': 'carousel',
                                      'limit': 12,
                                      'link': '/products?sort=newest'}},
                        {'id': 'promo',
                         'enabled': True,
                         'type': 'promo_banner',
                         'settings': {'title': 'Everything {store}',
                                      'text': 'The full range, in one place.',
                                      'button_label': 'Shop all',
                                      'link': '/products'}},
                        {'id': 'featured',
                         'enabled': True,
                         'type': 'product_rail',
                         'settings': {'title': 'Top picks',
                                      'source': 'featured',
                                      'layout': 'grid',
                                      'limit': 8,
                                      'link': '/products'}},
                        {'id': 'testimonials',
                         'enabled': True,
                         'type': 'testimonials',
                         'settings': {'title': 'Reviews', 'limit': 3}},
                        {'id': 'trust',
                         'enabled': True,
                         'type': 'trust_badges',
                         'settings': {'items': [{'icon': 'cod',
                                                 'title': 'Cash on delivery',
                                                 'text': 'Pay when your order arrives'},
                                                {'icon': 'secure',
                                                 'title': 'Secure checkout',
                                                 'text': 'Your details stay private'},
                                                {'icon': 'shipping',
                                                 'title': 'Ships across India',
                                                 'text': 'Tracked to your door'},
                                                {'icon': 'whatsapp',
                                                 'title': 'Help on WhatsApp',
                                                 'text': 'Talk to the store directly'}]}}]}}


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _constraints(templates: tuple[str, ...], history: tuple[str, ...], sources: tuple[str, ...]) -> None:
    op.create_check_constraint("theme_valid", "stores", _in("theme", templates))
    op.create_check_constraint("template_valid", "store_themes", _in("template", templates))
    op.create_check_constraint("template_valid", "store_theme_versions", _in("template", history))
    op.create_check_constraint("source_valid", "store_theme_versions", _in("source", sources))


def _drop_constraints() -> None:
    op.drop_constraint("theme_valid", "stores", type_="check")
    op.drop_constraint("template_valid", "store_themes", type_="check")
    op.drop_constraint("template_valid", "store_theme_versions", type_="check")
    op.drop_constraint("source_valid", "store_theme_versions", type_="check")


def upgrade() -> None:
    bind = op.get_bind()
    _drop_constraints()

    bind.execute(sa.text("UPDATE stores SET theme = CASE WHEN theme = 'street' THEN 'pulse' ELSE 'classic' END "
                         "WHERE theme NOT IN ('classic', 'pulse')"))

    rows = bind.execute(sa.text("SELECT id, tenant_id, template FROM store_themes")).fetchall()
    for row in rows:
        template = row.template if row.template in TEMPLATES else TO_NEW.get(row.template, "classic")
        document = json.dumps(PRESETS[template])
        version = bind.execute(
            sa.text("SELECT COALESCE(MAX(version), 0) + 1 FROM store_theme_versions WHERE tenant_id = :t"),
            {"t": row.tenant_id},
        ).scalar_one()
        bind.execute(
            sa.text(
                "INSERT INTO store_theme_versions (id, tenant_id, version, template, document, source, created_at) "
                "VALUES (gen_random_uuid(), :t, :v, :template, CAST(:doc AS jsonb), 'migration', now())"
            ),
            {"t": row.tenant_id, "v": version, "template": template, "doc": document},
        )
        bind.execute(
            sa.text(
                "UPDATE store_themes SET template = :template, published = CAST(:doc AS jsonb), "
                "published_version = :v, published_at = now(), updated_at = now() WHERE id = :id"
            ),
            {"template": template, "doc": document, "v": version, "id": row.id},
        )
        bind.execute(sa.text("UPDATE stores SET theme = :template WHERE tenant_id = :t"), {"template": template, "t": row.tenant_id})

    bind.execute(sa.text(
        "UPDATE store_themes SET draft = NULL, draft_updated_at = NULL, draft_updated_by_user_id = NULL "
        "WHERE draft IS NOT NULL AND COALESCE(draft->>'schema_version', '') <> '2'"
    ))

    _constraints(TEMPLATES, HISTORY_TEMPLATES, SOURCES)

    op.add_column("cms_site_settings", sa.Column("announcement_text", sa.String(length=160), nullable=True))
    op.add_column("cms_site_settings", sa.Column("announcement_link", sa.String(length=500), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    op.drop_column("cms_site_settings", "announcement_link")
    op.drop_column("cms_site_settings", "announcement_text")

    _drop_constraints()

    bind.execute(sa.text("DELETE FROM store_theme_versions WHERE document->>'schema_version' = '2'"))
    bind.execute(sa.text("DELETE FROM store_themes t WHERE NOT EXISTS "
                         "(SELECT 1 FROM store_theme_versions v WHERE v.tenant_id = t.tenant_id)"))
    bind.execute(sa.text(
        "UPDATE store_themes t SET template = v.template, published = v.document, published_version = v.version, "
        "draft = NULL, draft_updated_at = NULL, draft_updated_by_user_id = NULL, updated_at = now() "
        "FROM (SELECT DISTINCT ON (tenant_id) tenant_id, template, document, version FROM store_theme_versions "
        "ORDER BY tenant_id, version DESC) v WHERE v.tenant_id = t.tenant_id"
    ))
    bind.execute(sa.text("UPDATE stores s SET theme = t.template FROM store_themes t WHERE t.tenant_id = s.tenant_id"))
    bind.execute(sa.text("UPDATE stores SET theme = 'street' WHERE theme = 'pulse'"))

    _constraints(OLD_TEMPLATES, OLD_TEMPLATES, OLD_SOURCES)
