"""The templates' starting documents, on the one theme engine.

A preset is where a store starts when it picks a template; after that the
store's own document is what counts. Every preset must pass ThemeDocument
(tests/themes check this), so a preset can be published as is. The storefront
keeps a copy for when the API is unreachable (src/lib/storefront/themeFallback.ts):
keep the two in step.

The designs:
- classic: the size.co.uk layout (white, ink, signal orange; Inter only,
  square corners). Full-bleed hero, category cards, "Top Picks" carousel,
  contained banner, banner grid (lookbook), "New In" carousel, orange
  Instagram band. Reviews and the trust strip are there but start off.
  The storefront draws it with components/classic/.
- pulse: bold and product-led (white, ink, electric blue; one sans-serif,
  rounded). Short banner, round category chips, product rails first.
"""

from __future__ import annotations

import copy
from typing import Any

from app.themes.constants import CLASSIC, PULSE, SCHEMA_VERSION

_TRUST: list[dict[str, Any]] = [
    {"icon": "cod", "title": "Cash on delivery", "text": "Pay when your order arrives"},
    {"icon": "secure", "title": "Secure checkout", "text": "Your details stay private"},
    {"icon": "shipping", "title": "Ships across India", "text": "Tracked to your door"},
    {"icon": "whatsapp", "title": "Help on WhatsApp", "text": "Talk to the store directly"},
]

_CLASSIC: dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "template": CLASSIC,
    "tokens": {
        "colors": {
            "background": "#ffffff",
            "surface": "#f4f4f4",
            "text": "#111111",
            "muted": "#737373",
            "accent": "#ff5000",
        },
        "fonts": {"heading": "Inter", "body": "Inter"},
        "radius": "none",
        "spacing": "compact",
    },
    "sections": [
        {"id": "hero", "type": "hero_slider", "enabled": True,
         "settings": {"height": "tall", "autoplay": True, "button_label": "Shop Now"}},
        {"id": "categories", "type": "category_grid", "enabled": True,
         "settings": {"title": "Shop by category", "style": "tiles", "limit": 10}},
        {"id": "featured", "type": "product_rail", "enabled": True,
         "settings": {"title": "Top Picks", "source": "featured", "layout": "carousel", "limit": 12,
                      "link": "/products"}},
        {"id": "promo", "type": "promo_banner", "enabled": True,
         "settings": {"title": "New in at {store}",
                      "text": "Fresh drops land every week. Be first in line.",
                      "button_label": "Shop Now", "link": "/products?sort=newest"}},
        {"id": "lookbook", "type": "lookbook", "enabled": True,
         "settings": {"title": "Shop the look", "limit": 3}},
        {"id": "new-in", "type": "product_rail", "enabled": True,
         "settings": {"title": "New In", "source": "newest", "layout": "carousel", "limit": 12,
                      "link": "/products?sort=newest"}},
        {"id": "testimonials", "type": "testimonials", "enabled": False,
         "settings": {"title": "What our customers say", "limit": 3}},
        {"id": "instagram", "type": "instagram", "enabled": True,
         "settings": {"title": "Follow us on Instagram", "text": "New drops and restocks, first."}},
        {"id": "trust", "type": "trust_badges", "enabled": False, "settings": {"items": _TRUST}},
    ],
}  # fmt: skip

_PULSE: dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "template": PULSE,
    "tokens": {
        "colors": {
            "background": "#ffffff",
            "surface": "#f2f3f7",
            "text": "#0f1115",
            "muted": "#626875",
            "accent": "#2f54eb",
        },
        "fonts": {"heading": "Inter", "body": "Inter"},
        "radius": "large",
        "spacing": "compact",
    },
    "sections": [
        {"id": "hero", "type": "hero_slider", "enabled": True,
         "settings": {"height": "short", "autoplay": True, "button_label": "Shop the drop"}},
        {"id": "categories", "type": "category_grid", "enabled": True,
         "settings": {"title": "Browse", "style": "circles", "limit": 10}},
        {"id": "new-in", "type": "product_rail", "enabled": True,
         "settings": {"title": "Just in", "source": "newest", "layout": "carousel", "limit": 12,
                      "link": "/products?sort=newest"}},
        {"id": "promo", "type": "promo_banner", "enabled": True,
         "settings": {"title": "Everything {store}", "text": "The full range, in one place.",
                      "button_label": "Shop all", "link": "/products"}},
        {"id": "featured", "type": "product_rail", "enabled": True,
         "settings": {"title": "Top picks", "source": "featured", "layout": "grid", "limit": 8, "link": "/products"}},
        {"id": "testimonials", "type": "testimonials", "enabled": True,
         "settings": {"title": "Reviews", "limit": 3}},
        {"id": "trust", "type": "trust_badges", "enabled": True, "settings": {"items": _TRUST}},
    ],
}  # fmt: skip

PRESETS: dict[str, dict[str, Any]] = {CLASSIC: _CLASSIC, PULSE: _PULSE}


def preset(template: str) -> dict[str, Any]:
    """A fresh copy of a template's starting document (callers may change it)."""
    try:
        return copy.deepcopy(PRESETS[template])
    except KeyError:
        raise ValueError(f"Unknown template: {template}") from None
