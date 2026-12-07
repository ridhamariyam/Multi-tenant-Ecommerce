from app.themes.constants import CLASSIC, LEGACY_THEMES, TEMPLATES

# A store's theme is its template (app.themes); the published document lives in store_themes.
STORE_THEMES = TEMPLATES
# Names from before the theme engine, still accepted from clients and mapped to a template.
LEGACY_THEME_NAMES = {k: v for k, v in LEGACY_THEMES.items() if k not in TEMPLATES}

# The one template every plan may use, and the Basic plan's fixed look. New
# brands start on Basic (see subscriptions.service.start_trial), so it is also
# the default. Any other theme needs the theme_templates_all feature to switch
# to; a store that already has one keeps it after a downgrade.
CLASSIC_THEME = CLASSIC
DEFAULT_THEME = CLASSIC_THEME

# Subdomains no brand may claim: platform hosts and common infrastructure names.
RESERVED_SUBDOMAINS = frozenset(
    {
        "www", "api", "admin", "app", "dashboard", "platform", "studio", "static",
        "media", "cdn", "assets", "mail", "smtp", "ftp", "status", "help", "support",
        "docs", "blog", "auth", "login", "signup", "billing", "webhooks", "minio",
    }
)
