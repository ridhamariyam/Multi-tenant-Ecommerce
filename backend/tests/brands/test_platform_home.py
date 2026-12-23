"""The platform's root domain shows the Ecommee website; every brand host shows its shop."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest_asyncio

from app.core.config import get_settings
from app.stores.models import Store

RESOLVE = "/api/v1/storefront/resolve"


@pytest_asyncio.fixture(loop_scope="session")
async def platform_store(session, tenant):
    """The platform's own (seed) brand, with its published store."""
    session.add(Store(tenant_id=tenant.id, name="Ecommee", subdomain=tenant.slug, published=True, published_at=datetime.now(timezone.utc)))
    await session.commit()
    return tenant


async def test_the_root_host_is_the_platform_home(platform, platform_store):
    response = await platform.get(RESOLVE, headers={"Host": "localhost:3000"})

    assert response.status_code == 200, response.text
    home = response.json()["data"]["platform_home"]
    console = get_settings().console_base_url
    assert home == {"signup_url": f"{console}/start", "console_url": f"{console}/", "demo_url": "http://demo.localhost:3000"}


async def test_a_brand_host_is_a_shop(platform, brand_a):
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand_a.headers)

    response = await platform.get(RESOLVE, headers={"Host": f"{brand_a.subdomain}.localhost"})

    assert response.status_code == 200, response.text
    assert response.json()["data"]["platform_home"] is None


async def test_the_platform_store_on_its_own_subdomain_is_a_shop(platform, platform_store):
    response = await platform.get(RESOLVE, headers={"Host": f"{platform_store.slug}.localhost"})

    assert response.status_code == 200, response.text
    assert response.json()["data"]["platform_home"] is None


async def test_the_website_has_no_sign_up_address_while_sign_up_is_closed(platform, platform_store, monkeypatch):
    monkeypatch.setattr(get_settings(), "feature_public_signup", False)
    response = await platform.get(RESOLVE, headers={"Host": "localhost:3000"})
    assert response.json()["data"]["platform_home"]["signup_url"] is None
