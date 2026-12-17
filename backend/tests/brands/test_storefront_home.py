"""GET /storefront/home: own looks, the demo looks (platform store only) or a product grid."""

from __future__ import annotations

import pytest_asyncio

from app.looks.home import looks_subtitle
from app.subscriptions.constants import SubscriptionStatus
from app.subscriptions.service import SubscriptionService
from tests.brands.conftest import create_look, create_product, create_sellable_product

HOME = "/api/v1/storefront/home"
STORE = "/api/v1/brand/store"



@pytest_asyncio.fixture(loop_scope="session")
async def looks_brand(make_merchant, make_brand):
    """A store with lookbooks (an extra switched on for a Custom client)."""
    return await make_brand(await make_merchant("looks@home.example.com"), "Looks Home", features=("lookbooks",))

async def _published(platform, brand) -> dict[str, str]:
    response = await platform.post(f"{STORE}/publish", json={"published": True}, headers=brand.headers)
    assert response.status_code == 200, response.text
    return {"Host": f"{brand.subdomain}.localhost"}


async def test_a_published_brand_with_no_looks_gets_a_product_grid_not_the_demo_looks(platform, brand_a):
    host = await _published(platform, brand_a)
    await create_sellable_product(platform, brand_a, "Linen Shirt")
    await create_sellable_product(platform, brand_a, "Canvas Tote")

    data = (await platform.get(HOME, headers=host)).json()["data"]

    assert data["layout"] == "products"
    assert data["look_count"] == 0 and data["subtitle"] is None
    assert {p["name"] for p in data["products"]} == {"Linen Shirt", "Canvas Tote"}


async def test_the_grid_prefers_featured_products(platform, brand_a):
    host = await _published(platform, brand_a)
    await create_sellable_product(platform, brand_a, "Plain Tee")
    featured = await create_sellable_product(platform, brand_a, "Hero Jacket")
    patched = await platform.patch(
        f"/api/v1/catalogue/products/{featured['id']}", json={"is_featured": True}, headers=brand_a.headers
    )
    assert patched.status_code == 200, patched.text

    data = (await platform.get(HOME, headers=host)).json()["data"]

    assert [p["name"] for p in data["products"]] == ["Hero Jacket"]


async def test_a_brand_with_published_looks_shows_them_with_the_right_count(platform, looks_brand):
    brand_a = looks_brand
    host = await _published(platform, brand_a)
    shirt = await create_sellable_product(platform, brand_a, "Oxford Shirt")
    trouser = await create_sellable_product(platform, brand_a, "Pleated Trouser")
    assert (await create_look(platform, brand_a, "Office", [shirt["id"]])).status_code == 200
    assert (await create_look(platform, brand_a, "Weekend", [trouser["id"]])).status_code == 200
    await create_look(platform, brand_a, "Unfinished", [shirt["id"]], publish=False)  # a draft: not counted

    data = (await platform.get(HOME, headers=host)).json()["data"]
    looks = (await platform.get("/api/v1/storefront/looks", headers=host)).json()["data"]

    assert data["layout"] == "looks" and data["look_count"] == 2 == len(looks)
    assert data["subtitle"] == "Two looks, styled head to toe. Tap a pin to see the piece."


async def test_one_look_is_singular(platform, looks_brand):
    brand_a = looks_brand
    host = await _published(platform, brand_a)
    shirt = await create_sellable_product(platform, brand_a, "Oxford Shirt")
    await create_look(platform, brand_a, "Office", [shirt["id"]])

    data = (await platform.get(HOME, headers=host)).json()["data"]

    assert data["look_count"] == 1
    assert data["subtitle"].startswith("One look, styled")


async def test_a_look_whose_every_pin_is_sold_out_is_skipped(platform, looks_brand):
    brand_a = looks_brand
    host = await _published(platform, brand_a)
    gone = await create_sellable_product(platform, brand_a, "Sold Out Coat", stock=0)
    live = await create_sellable_product(platform, brand_a, "Live Scarf")
    draft = await create_product(platform, brand_a, "Draft Belt", active=False)
    await create_look(platform, brand_a, "Empty rail", [gone["id"]])
    await create_look(platform, brand_a, "Mixed rail", [gone["id"], live["id"], draft["id"]])

    data = (await platform.get(HOME, headers=host)).json()["data"]
    looks = (await platform.get("/api/v1/storefront/looks", headers=host)).json()["data"]

    assert data["look_count"] == 1 and [look["title"] for look in looks] == ["Mixed rail"]


async def test_only_the_platform_demo_store_gets_the_built_in_looks(platform, session, brand_a, brand_b):
    host_a = await _published(platform, brand_a)
    host_b = await _published(platform, brand_b)
    await SubscriptionService(session, brand_b.id).change_plan("PLATFORM", SubscriptionStatus.ACTIVE)

    assert (await platform.get(HOME, headers=host_a)).json()["data"]["layout"] == "products"
    assert (await platform.get(HOME, headers=host_b)).json()["data"]["layout"] == "demo_looks"


def test_the_subtitle_counts_in_words_and_digits():
    assert looks_subtitle(1).startswith("One look,")
    assert looks_subtitle(6).startswith("Six looks,")
    assert looks_subtitle(12).startswith("Twelve looks,")
    assert looks_subtitle(13).startswith("13 looks,")
