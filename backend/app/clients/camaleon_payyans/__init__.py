"""Camaleon Payyans (store slug "camaleonpayyans"): their banners and data scripts.

Their storefront look is in storefront-frontend/src/clients/camaleon-payyans/,
their dashboard entry in admin-frontend/src/clients/camaleon-payyans/.
"""

from pathlib import Path

from app.clients.shared.types import Client

CLIENT = Client(
    slug="camaleonpayyans",
    folder=Path(__file__).parent,
    banners=[
        ("banner-1.jpg", "Navy and white check shirt with stone chinos"),
        ("banner-2.jpg", "Navy buffalo check shirt with beige trousers"),
        ("banner-3.jpg", "Olive plaid flannel shirt, folded on a basketball"),
    ],
)
