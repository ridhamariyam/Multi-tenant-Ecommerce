"""The policies a client accepts before paying. Change a version whenever the page's text changes.

The pages are on ecommee.online (storefront-frontend/src/app/ecommee-site); REFUND is
the same wording as the refund policy page, so change both together.
"""

from __future__ import annotations

VERSIONS = {"terms": "2026-12-23", "privacy": "2026-12-23", "refund": "2026-12-23"}

REFUND = (
    "The setup fee is not refundable.",
    "If you don't like the preview after your free changes, we refund your first month (or year), as long as your store has not gone live.",
)
DOMAIN = "You buy the domain in your own name and pay the domain company for it, including renewals."
