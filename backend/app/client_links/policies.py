"""The policies a client accepts before paying. Change a version whenever the page's text changes.

The pages are on ecommee.online (storefront-frontend/src/app/ecommee-site); REFUND is
the same wording as the refund policy page, so change both together.
"""

from __future__ import annotations

VERSIONS = {"terms": "2026-12-23.2", "privacy": "2026-12-23", "refund": "2026-12-23.2"}

REFUND = (
    "The setup fee, templates, extras, domain connection and Custom build price are not refundable.",
    "We refund your first month's plan payment (or first year's) if you ask by the end of the day after your store goes live. After that, there are no refunds.",
)
DOMAIN = "You buy the domain in your own name and pay the domain company for it, including renewals."
