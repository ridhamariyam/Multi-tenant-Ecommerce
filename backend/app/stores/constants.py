STORE_THEMES = ("runway", "minimal", "street")

# New brands start on the Basic plan (see subscriptions.service.start_trial),
# so this is the Basic plan's look: a bold, sporty retail storefront.
DEFAULT_THEME = "street"

# Subdomains no brand may claim: platform hosts and common infrastructure names.
RESERVED_SUBDOMAINS = frozenset(
    {
        "www", "api", "admin", "app", "dashboard", "platform", "studio", "static",
        "media", "cdn", "assets", "mail", "smtp", "ftp", "status", "help", "support",
        "docs", "blog", "auth", "login", "signup", "billing", "webhooks", "minio",
    }
)
