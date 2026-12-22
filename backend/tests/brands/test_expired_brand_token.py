"""An expired dashboard login says so (401), so the dashboard renews it and retries.

Live 22 Dec 2026: Camaleon's brand token ran out after 30 minutes while adding
products; the dashboard host is no store, so every call answered 404
"Unknown storefront domain" and the dashboard never renewed the session.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings


def _expired(token: str) -> str:
    settings = get_settings()
    claims = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    claims["exp"] = int((datetime.now(UTC) - timedelta(minutes=1)).timestamp())
    return jwt.encode(claims, settings.jwt_secret, algorithm=settings.jwt_algorithm)


async def test_an_expired_brand_token_is_a_401_not_an_unknown_store(platform, brand_a):
    headers = {"Authorization": f"Bearer {_expired(brand_a.token)}"}

    listed = await platform.get("/api/v1/catalogue/products", headers=headers)
    added = await platform.post("/api/v1/catalogue/attributes", json={"name": "Size"}, headers=headers)

    for response in (listed, added):
        assert response.status_code == 401, response.text
        assert response.json()["error"]["code"] == "TOKEN_EXPIRED"


async def test_a_garbled_token_is_a_401(platform):
    response = await platform.get(
        "/api/v1/catalogue/products", headers={"Authorization": "Bearer not-a-token"}
    )

    assert response.status_code == 401


async def test_no_token_at_an_unknown_host_is_still_an_unknown_store(platform):
    response = await platform.get("/api/v1/catalogue/products")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "UNKNOWN_STOREFRONT"


async def test_the_live_token_still_works(platform, brand_a):
    response = await platform.get("/api/v1/catalogue/products", headers=brand_a.headers)

    assert response.status_code == 200
