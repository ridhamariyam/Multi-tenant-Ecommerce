"""Store templates and the design-token choices a theme may use.

Kept free of app imports: app.stores.constants and the migrations read it.
"""

from __future__ import annotations

# The five templates: presets of one engine (app.themes.presets). Classic is
# every plan's template and Basic's only one.
TEMPLATES = ("classic", "modern", "luxe", "street", "ethnic")
CLASSIC = "classic"
STREET = "street"

# Store themes before the engine, and the template each one became
# (migration c9e1f3a5b7d9): runway and minimal drew the same luxe design.
LEGACY_THEMES = {"runway": "luxe", "minimal": "modern", "classic": "classic", "street": "street"}

SCHEMA_VERSION = 1
MAX_SECTIONS = 40
# Versions the history endpoint lists (all are kept).
VERSION_HISTORY_LIMIT = 50

# Google Fonts the storefront loads; a theme may only name these.
FONTS = ("Inter", "Montserrat", "Playfair Display")
RADII = ("none", "small", "medium", "large", "pill")
SPACINGS = ("compact", "regular", "airy")

# How a published version came about.
VERSION_SOURCES = ("migration", "created", "publish", "template")
