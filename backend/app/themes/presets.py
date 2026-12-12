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
- sol: bright and friendly. Two banners side by side, a large welcome
  statement (serif with sans), tall category panels, coral colour blocks.
- loom: calm and crafted. Banners stacked full width, the brand story,
  category tiles, two best-seller rows, warm stone tones.
- gallery: editorial. Stacked full-width photos with short headlines,
  lots of white space, a small product grid, black and white.
- rive: soft and elegant. Cream background, Cormorant serif headings, a
  slideshow, a neat four-up product grid, navy accent.
- swell: loud and playful. One hero, big stats, a scrolling text band,
  chunky rounded blocks in a bright accent (Space Grotesk).
"""

from __future__ import annotations

import copy
from typing import Any

from app.themes.constants import CLASSIC, GALLERY, LOOM, PULSE, RIVE, SCHEMA_VERSION, SOL, SWELL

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
            "accent": "#eee4d2",
        },
        "fonts": {"heading": "Inter", "body": "Inter"},
        "radius": "none",
        "spacing": "compact",
    },
    "sections": [
        {"id": "hero", "type": "hero_slider", "enabled": True,
         "settings": {"height": "tall", "autoplay": True, "button_label": "Shop Now", "layout": "slider"}},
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
         "settings": {"height": "short", "autoplay": True, "button_label": "Shop the drop", "layout": "slider"}},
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


def _doc(template: str, colors: dict[str, str], heading: str, body: str, radius: str, spacing: str, sections: list) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "template": template,
        "tokens": {"colors": colors, "fonts": {"heading": heading, "body": body}, "radius": radius, "spacing": spacing},
        "sections": sections,
    }


_SOL = _doc(
    SOL,
    {"background": "#ffffff", "surface": "#fbf3ea", "text": "#141414", "muted": "#6b6b6b", "accent": "#ef4b3f"},
    "Cormorant Garamond", "DM Sans", "large", "regular",
    [
        {"id": "hero", "type": "hero_slider", "enabled": True,
         "settings": {"height": "tall", "autoplay": False, "button_label": "Shop the essentials", "layout": "split"}},
        {"id": "welcome", "type": "rich_text", "enabled": True,
         "settings": {"title": None, "text": None, "use_store_description": True}},
        {"id": "categories", "type": "category_grid", "enabled": True,
         "settings": {"title": "Find your favourites", "style": "panels", "limit": 3}},
        {"id": "best", "type": "product_rail", "enabled": True,
         "settings": {"title": "Best sellers", "source": "featured", "layout": "grid", "limit": 8, "link": "/products"}},
        {"id": "promo", "type": "promo_banner", "enabled": True,
         "settings": {"title": "A little gift from {store}", "text": "Wrapped and ready, delivered across India.",
                      "button_label": "Shop gifts", "link": "/products"}},
        {"id": "lookbook", "type": "lookbook", "enabled": True, "settings": {"title": "Shop the look", "limit": 3}},
        {"id": "testimonials", "type": "testimonials", "enabled": True, "settings": {"title": "Loved by our customers", "limit": 3}},
        {"id": "instagram", "type": "instagram", "enabled": True,
         "settings": {"title": "Say hello on Instagram", "text": "New launches and behind the scenes."}},
    ],
)  # fmt: skip

_LOOM = _doc(
    LOOM,
    {"background": "#faf8f5", "surface": "#ece6dc", "text": "#2b2620", "muted": "#7d7468", "accent": "#5e4b3c"},
    "Montserrat", "Inter", "none", "regular",
    [
        {"id": "hero", "type": "hero_slider", "enabled": True,
         "settings": {"height": "tall", "autoplay": False, "button_label": "Discover", "layout": "stacked"}},
        {"id": "story", "type": "rich_text", "enabled": True,
         "settings": {"title": "Made to last", "text": None, "use_store_description": True}},
        {"id": "categories", "type": "category_grid", "enabled": True,
         "settings": {"title": "Shop by collection", "style": "panels", "limit": 2}},
        {"id": "best", "type": "product_rail", "enabled": True,
         "settings": {"title": "Best sellers", "source": "featured", "layout": "grid", "limit": 4, "link": "/products"}},
        {"id": "new-in", "type": "product_rail", "enabled": True,
         "settings": {"title": "New this season", "source": "newest", "layout": "grid", "limit": 4,
                      "link": "/products?sort=newest"}},
        {"id": "promo", "type": "promo_banner", "enabled": True,
         "settings": {"title": "The limited edition", "text": "Small runs, made with care. Once they are gone, they are gone.",
                      "button_label": "Discover now", "link": "/products"}},
        {"id": "lookbook", "type": "lookbook", "enabled": True, "settings": {"title": "Styled by {store}", "limit": 3}},
        {"id": "trust", "type": "trust_badges", "enabled": True, "settings": {"items": _TRUST}},
    ],
)  # fmt: skip

_GALLERY = _doc(
    GALLERY,
    {"background": "#ffffff", "surface": "#f3f3f1", "text": "#111111", "muted": "#7a7a7a", "accent": "#111111"},
    "Inter", "Inter", "none", "airy",
    [
        {"id": "hero", "type": "hero_slider", "enabled": True,
         "settings": {"height": "tall", "autoplay": False, "button_label": "Shop", "layout": "stacked"}},
        {"id": "lookbook", "type": "lookbook", "enabled": True, "settings": {"title": "Stories", "limit": 2}},
        {"id": "new-in", "type": "product_rail", "enabled": True,
         "settings": {"title": "New arrivals", "source": "newest", "layout": "grid", "limit": 4,
                      "link": "/products?sort=newest"}},
        {"id": "about", "type": "rich_text", "enabled": True,
         "settings": {"title": None, "text": None, "use_store_description": True}},
        {"id": "categories", "type": "category_grid", "enabled": True,
         "settings": {"title": "Collections", "style": "tiles", "limit": 4}},
        {"id": "instagram", "type": "instagram", "enabled": True, "settings": {"title": "Follow", "text": None}},
    ],
)  # fmt: skip

_RIVE = _doc(
    RIVE,
    {"background": "#fbf7f1", "surface": "#f1e9dd", "text": "#1f2233", "muted": "#7a7468", "accent": "#1f2a4d"},
    "Cormorant Garamond", "Inter", "small", "airy",
    [
        {"id": "hero", "type": "hero_slider", "enabled": True,
         "settings": {"height": "tall", "autoplay": True, "button_label": "Discover", "layout": "slider"}},
        {"id": "new-in", "type": "product_rail", "enabled": True,
         "settings": {"title": "New in", "source": "newest", "layout": "grid", "limit": 8,
                      "link": "/products?sort=newest"}},
        {"id": "categories", "type": "category_grid", "enabled": True,
         "settings": {"title": "Our collections", "style": "tiles", "limit": 4}},
        {"id": "story", "type": "rich_text", "enabled": True,
         "settings": {"title": "Our story", "text": None, "use_store_description": True}},
        {"id": "lookbook", "type": "lookbook", "enabled": True, "settings": {"title": "The lookbook", "limit": 3}},
        {"id": "featured", "type": "product_rail", "enabled": True,
         "settings": {"title": "Favourites", "source": "featured", "layout": "carousel", "limit": 12, "link": "/products"}},
        {"id": "testimonials", "type": "testimonials", "enabled": True, "settings": {"title": "Kind words", "limit": 3}},
        {"id": "instagram", "type": "instagram", "enabled": True,
         "settings": {"title": "Join us on Instagram", "text": "Every new piece, first."}},
    ],
)  # fmt: skip

_SWELL = _doc(
    SWELL,
    {"background": "#fffdf7", "surface": "#fff1c9", "text": "#111111", "muted": "#5f5f5f", "accent": "#ff5a36"},
    "Space Grotesk", "Space Grotesk", "large", "regular",
    [
        {"id": "hero", "type": "hero_slider", "enabled": True,
         "settings": {"height": "tall", "autoplay": True, "button_label": "Learn more", "layout": "slider"}},
        {"id": "stats", "type": "stats", "enabled": True,
         "settings": {"items": [{"value": "100%", "label": "Made in India"}, {"value": "7 days", "label": "Easy exchanges"},
                                {"value": "COD", "label": "Pay on delivery"}]}},
        {"id": "ticker", "type": "marquee", "enabled": True,
         "settings": {"text": "Free shipping across India · Cash on delivery · Easy exchanges"}},
        {"id": "featured", "type": "product_rail", "enabled": True,
         "settings": {"title": "The line-up", "source": "featured", "layout": "carousel", "limit": 12, "link": "/products"}},
        {"id": "story", "type": "rich_text", "enabled": True,
         "settings": {"title": "Why {store}", "text": None, "use_store_description": True}},
        {"id": "categories", "type": "category_grid", "enabled": True,
         "settings": {"title": "Pick your vibe", "style": "panels", "limit": 3}},
        {"id": "promo", "type": "promo_banner", "enabled": True,
         "settings": {"title": "Fresh drop", "text": "New colours just landed.", "button_label": "Shop now",
                      "link": "/products?sort=newest"}},
        {"id": "instagram", "type": "instagram", "enabled": True,
         "settings": {"title": "Tag us", "text": "Show us how you wear it."}},
    ],
)  # fmt: skip

PRESETS: dict[str, dict[str, Any]] = {
    CLASSIC: _CLASSIC, PULSE: _PULSE, SOL: _SOL, LOOM: _LOOM, GALLERY: _GALLERY, RIVE: _RIVE, SWELL: _SWELL,
}  # fmt: skip


def preset(template: str) -> dict[str, Any]:
    """A fresh copy of a template's starting document (callers may change it)."""
    try:
        return copy.deepcopy(PRESETS[template])
    except KeyError:
        raise ValueError(f"Unknown template: {template}") from None
