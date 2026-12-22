"""The platform team reviews sign-ups: list, details, set up the store from the answers, make it live, ask for changes."""

from __future__ import annotations

from sqlalchemy import func, select

from app.catalogue.models import Category, Product, ProductVariant
from app.cms.models import ContentPage, SiteSettings
from app.cod.models import CodSettings
from app.notifications.models import OutboxEmail
from app.pricing.models import ShippingSettings
from app.stores.models import Store
from tests.brands.test_onboarding import COMPLETE

APP = "/api/v1/brand/application"
ADMIN = "/api/v1/platform/admin/applications"


async def _submitted(platform, make_merchant, make_brand, email, name="Review Shop"):
    brand = await make_brand(await make_merchant(email), name, plan="TRIAL")
    await platform.put(APP, json={"answers": COMPLETE, "plan_code": "BASIC"}, headers=brand.headers)
    assert (await platform.post(f"{APP}/submit", headers=brand.headers)).status_code == 200
    return brand


async def test_only_the_platform_team_sees_applications(platform, make_merchant, make_brand):
    brand = await _submitted(platform, make_merchant, make_brand, "private@review.example.com")

    assert (await platform.get(ADMIN, headers=brand.owner.headers)).status_code == 403
    assert (await platform.get(ADMIN, headers=brand.headers)).status_code in (401, 403)


async def test_the_list_and_the_summary(platform, make_merchant, make_brand):
    admin = await make_merchant("ops@review.example.com", platform_admin=True)
    brand = await _submitted(platform, make_merchant, make_brand, "listed@review.example.com", "Listed Shop")
    await make_brand(await make_merchant("plain@review.example.com"), "No Application")

    rows = (await platform.get(ADMIN, headers=admin.headers)).json()["data"]
    summary = (await platform.get(f"{ADMIN}/summary", headers=admin.headers)).json()["data"]
    detail = (await platform.get(f"{ADMIN}/{brand.id}", headers=admin.headers)).json()["data"]

    assert [r["brand_name"] for r in rows] == ["Listed Shop"]
    row = rows[0]
    assert row["status"] == "SUBMITTED" and row["paid"] is False and row["owner_email"] == "listed@review.example.com"
    assert summary == {"waiting": 1, "live_last_7_days": 0, "revenue_this_month": 0}
    assert detail["answers"]["look"]["tagline"] == "Style for all" and detail["missing"] == []


async def test_set_up_store_fills_the_store_and_never_duplicates(platform, session, make_merchant, make_brand):
    admin = await make_merchant("setup@review.example.com", platform_admin=True)
    brand = await _submitted(platform, make_merchant, make_brand, "filled@review.example.com")

    first = await platform.post(f"{ADMIN}/{brand.id}/setup", headers=admin.headers)
    second = await platform.post(f"{ADMIN}/{brand.id}/setup", headers=admin.headers)

    assert first.status_code == 200, first.text and second.status_code == 200
    tid = brand.id
    count = lambda model: session.scalar(select(func.count()).select_from(model).where(model.tenant_id == tid))  # noqa: E731
    assert await count(Category) == 2 and await count(Product) == 3 and await count(ProductVariant) == 3
    assert sorted((await session.scalars(select(ContentPage.slug).where(ContentPage.tenant_id == tid))).all()) == ["about", "shipping-returns"]
    store = await session.scalar(select(Store).where(Store.tenant_id == tid))
    await session.refresh(store)
    assert (store.primary_color, store.logo_url, store.published) == ("#5F259F", "https://cdn.example.com/logo.png", False)
    site = await session.scalar(select(SiteSettings).where(SiteSettings.tenant_id == tid))
    assert site.tagline == "Style for all" and site.whatsapp_number == "+919446113511"
    assert site.social_links == {"instagram": "https://www.instagram.com/example"}
    ship = await session.scalar(select(ShippingSettings).where(ShippingSettings.tenant_id == tid))
    assert ship.shipping_amount == 100 and ship.free_shipping_minimum is None
    cod = await session.scalar(select(CodSettings).where(CodSettings.tenant_id == tid))
    assert cod.is_enabled is False
    assert first.json()["data"]["set_up_at"]


async def test_make_live_publishes_and_tells_the_owner(platform, session, make_merchant, make_brand):
    admin = await make_merchant("live@review.example.com", platform_admin=True)
    brand = await _submitted(platform, make_merchant, make_brand, "golive@review.example.com")

    live = await platform.post(f"{ADMIN}/{brand.id}/live", json={"confirm_unpaid": True}, headers=admin.headers)
    summary = (await platform.get(f"{ADMIN}/summary", headers=admin.headers)).json()["data"]
    mine = (await platform.get(APP, headers=brand.headers)).json()["data"]

    assert live.status_code == 200, live.text and live.json()["data"]["status"] == "LIVE"
    store = await session.scalar(select(Store).where(Store.tenant_id == brand.id))
    await session.refresh(store)
    assert store.published is True and mine["status"] == "LIVE"
    assert summary["waiting"] == 0 and summary["live_last_7_days"] == 1
    sent = (await session.scalars(select(OutboxEmail).where(OutboxEmail.to_address == "golive@review.example.com"))).all()
    assert any("live" in e.subject.lower() for e in sent)


async def test_ask_for_changes_reopens_it_with_a_note(platform, session, make_merchant, make_brand):
    admin = await make_merchant("changes@review.example.com", platform_admin=True)
    brand = await _submitted(platform, make_merchant, make_brand, "fixit@review.example.com")

    asked = await platform.post(f"{ADMIN}/{brand.id}/changes", json={"note": "Please upload a clearer logo."}, headers=admin.headers)
    mine = (await platform.get(APP, headers=brand.headers)).json()["data"]

    assert asked.status_code == 200, asked.text
    assert mine["status"] == "CHANGES_REQUESTED" and mine["review_note"] == "Please upload a clearer logo."
    sent = (await session.scalars(select(OutboxEmail).where(OutboxEmail.to_address == "fixit@review.example.com"))).all()
    assert any("clearer logo" in (e.text_body or "") for e in sent)


async def test_set_up_store_refuses_answers_that_are_not_complete(platform, session, make_merchant, make_brand):
    admin = await make_merchant("half@review.example.com", platform_admin=True)
    brand = await make_brand(await make_merchant("draft@review.example.com"), "Half Shop", plan="TRIAL")
    await platform.put(APP, json={"answers": {"shop": COMPLETE["shop"], "catalogue": {"categories": ["Shirts"], "products": [{"name": "No photo", "price": ""}]}}}, headers=brand.headers)

    response = await platform.post(f"{ADMIN}/{brand.id}/setup", headers=admin.headers)

    assert response.status_code == 400
    assert "missing" in response.json()["message"]
    assert await session.scalar(select(func.count()).select_from(Product).where(Product.tenant_id == brand.id)) == 0
    assert await session.scalar(select(func.count()).select_from(ContentPage).where(ContentPage.tenant_id == brand.id)) == 0
