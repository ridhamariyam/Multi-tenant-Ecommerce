"""Store templates and the design-token choices a theme may use.

Kept free of app imports: app.stores.constants and the migrations read it.
The template registry (names, descriptions, who may pick one) is
app.themes.registry; adding a template is described in docs/adding-a-template.md.
"""

from __future__ import annotations

# Templates a store can use today: presets of one engine (app.themes.presets).
# Classic is every plan's template and Basic's only one.
# Pro (theme_templates_all) also gets five editorial templates added 2026-12-12:
# sol, loom, gallery, rive and swell.
TEMPLATES = ("classic", "pulse", "sol", "loom", "gallery", "rive", "swell")
CLASSIC = "classic"
PULSE = "pulse"
SOL = "sol"
LOOM = "loom"
GALLERY = "gallery"
RIVE = "rive"
SWELL = "swell"

# Templates that existed before (migration e2a4c6e8f0b1). They stay valid in
# store_theme_versions so history is kept, but nothing can use them again.
RETIRED_TEMPLATES = ("modern", "luxe", "street", "ethnic")
HISTORY_TEMPLATES = TEMPLATES + RETIRED_TEMPLATES

# Every older name a store or client may still send, and the template it is now.
LEGACY_THEMES = {
    "runway": CLASSIC,
    "minimal": CLASSIC,
    "modern": CLASSIC,
    "luxe": CLASSIC,
    "ethnic": CLASSIC,
    "street": PULSE,
    **{t: t for t in TEMPLATES},
}

# 2: the original Classic/Pulse section set. Version 1 documents (the retired
# templates) are kept in history but can't be restored.
SCHEMA_VERSION = 2
MAX_SECTIONS = 40
# Versions the history endpoint lists (all are kept).
VERSION_HISTORY_LIMIT = 50

# Google Fonts the storefront loads; a theme may only name these.
FONTS = ("Inter", "Montserrat", "Playfair Display", "Cormorant Garamond", "DM Sans", "Space Grotesk")
SERIF_FONTS = ("Playfair Display", "Cormorant Garamond")
RADII = ("none", "small", "medium", "large", "pill")
SPACINGS = ("compact", "regular", "airy")

# How a published version came about. "operator": a platform admin assigned it.
VERSION_SOURCES = ("migration", "created", "publish", "template", "operator")
