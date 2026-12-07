"""The five templates, as theme documents on the one engine.

A preset is where a store starts when it picks a template; after that the
store's own document is what counts. Every preset must pass ThemeDocument
(tests/themes check this), so a preset can be published as is.

Phase 2a ports today's two looks without changing what shoppers see:
- classic, modern, luxe and ethnic draw the luxe storefront: the runway
  lookbook when the store has looks, otherwise the product grid home.
- street draws the Street home, one section per block it already had.
Phase 2b gives each template its own sections and tokens.
"""

from __future__ import annotations

import copy
from typing import Any

from app.themes.constants import TEMPLATES

# The luxe storefront's colours and type (globals.css: --cliq-midnight-navy,
# --cliq-champagne-gold; Playfair Display headings, Montserrat body).
_LUXE_TOKENS: dict[str, Any] = {
    "colors": {
        "background": "#ffffff",
        "surface": "#f6e4cf",
        "text": "#0d133c",
        "muted": "#6b6f86",
        "accent": "#0d133c",
    },
    "fonts": {"heading": "Playfair Display", "body": "Montserrat"},
    "radius": "none",
    "spacing": "regular",
}

# Street.module.css: --st-ink, --st-media, --st-grey, --st-orange; Inter throughout.
_STREET_TOKENS: dict[str, Any] = {
    "colors": {
        "background": "#ffffff",
        "surface": "#f3f3f3",
        "text": "#111111",
        "muted": "#737373",
        "accent": "#ff5000",
    },
    "fonts": {"heading": "Inter", "body": "Inter"},
    "radius": "pill",
    "spacing": "compact",
}

_LOOKBOOK_HOME: list[dict[str, Any]] = [
    {"id": "lookbook", "type": "lookbook", "enabled": True, "settings": {"layout": "runway"}},
    {
        "id": "products",
        "type": "product_grid",
        "enabled": True,
        "settings": {"heading": None, "show_description": True, "only_without_lookbook": True},
    },
]

_STREET_HOME: list[dict[str, Any]] = [
    {
        "id": "hero",
        "type": "hero",
        "enabled": True,
        "settings": {"style": "wordmark", "heading": None, "show_category_links": True, "show_description": True},
    },
    {"id": "quick-links", "type": "quick_links", "enabled": True, "settings": {"label": "Shop by"}},
    {
        "id": "featured",
        "type": "product_carousel",
        "enabled": True,
        "settings": {"title": "Featured", "source": "featured", "link": "/products", "hide_if_same_as_featured": False},
    },
    {
        "id": "new-in-banner",
        "type": "text_banner",
        "enabled": True,
        "settings": {"title": "New In", "subtitle": "The latest from {store}", "link": "/products?sort=newest"},
    },
    {"id": "categories", "type": "category_carousel", "enabled": True, "settings": {"title": "Spotlight Categories"}},
    {
        "id": "new-in",
        "type": "product_carousel",
        "enabled": True,
        "settings": {
            "title": "New In",
            "source": "newest",
            "link": "/products?sort=newest",
            "hide_if_same_as_featured": True,
        },
    },
    {"id": "banners", "type": "banner_grid", "enabled": True, "settings": {"button_label": "Shop Now"}},
    {"id": "prices", "type": "price_grid", "enabled": True, "settings": {"title": "Shop by Price"}},
    {
        "id": "trending",
        "type": "trending_grid",
        "enabled": True,
        "settings": {"title": "Trending Now", "link_label": "View all"},
    },
    {
        "id": "spotlight",
        "type": "featured_product",
        "enabled": True,
        "settings": {"eyebrow": "Spotlight", "pairs_title": "Complete the look"},
    },
    {
        "id": "more",
        "type": "button_row",
        "enabled": True,
        "settings": {
            "buttons": [
                {"label": "Shop all products", "link": "/products", "style": "dark"},
                {"label": "Shop new in", "link": "/products?sort=newest", "style": "light"},
            ]
        },
    },
    {"id": "services", "type": "service_tiles", "enabled": True, "settings": {}},
]

PRESETS: dict[str, dict[str, Any]] = {
    template: {
        "schema_version": 1,
        "template": template,
        "tokens": _STREET_TOKENS if template == "street" else _LUXE_TOKENS,
        "sections": _STREET_HOME if template == "street" else _LOOKBOOK_HOME,
    }
    for template in TEMPLATES
}


def preset(template: str) -> dict[str, Any]:
    """A fresh copy of a template's starting document (callers may change it)."""
    try:
        return copy.deepcopy(PRESETS[template])
    except KeyError:
        raise ValueError(f"Unknown template: {template}") from None
