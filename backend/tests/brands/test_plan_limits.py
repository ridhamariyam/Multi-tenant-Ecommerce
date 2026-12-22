"""Every limit at its boundary on every plan, enforced by the API.

Rows below the boundary are inserted directly (Pro allows 10,000 products);
the call that reaches the limit and the one past it go through the API.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import insert, select

from app.catalogue.models import Category, Product
from app.looks.models import Look
from app.subscriptions.constants import ALL_FEATURES, SubscriptionStatus
from app.subscriptions.models import CustomPlanTerms
from app.subscriptions.service import SubscriptionService
from app.users.models import User
from tests.brands.conftest import create_look, create_product, create_sellable_product

PRODUCTS = "/api/v1/catalogue/products"

# The plans document: products 50 / 500, staff logins 1 / 2; Custom is set per client.
PRODUCT_LIMITS = {"BASIC": 100, "PRO": 1000, "CUSTOM": 7}
STAFF_LIMITS = {"BASIC": 1, "PRO": 2, "CUSTOM": 2}
LOOK_LIMITS = {"CUSTOM": 3}  # lookbooks are an extra, for Custom clients only


async def _brand(plan, session, make_merchant, make_brand, label="limits"):
    brand = await make_brand(await make_merchant(f"{plan.lower()}-{label}@limits.example.com"), f"{plan} {label}", plan=plan)
    if plan == "CUSTOM":
        session.add(CustomPlanTerms(
            tenant_id=brand.id, monthly_price=300000, yearly_price=3000000, setup_fee=0,
            product_limit=PRODUCT_LIMITS["CUSTOM"], staff_limit=STAFF_LIMITS["CUSTOM"],
            published_look_limit=LOOK_LIMITS["CUSTOM"], monthly_message_quota=0, monthly_ai_images=0,
            features=ALL_FEATURES,
        ))  # fmt: skip
        await session.commit()
    return brand


async def _fill_products(session, brand_id, count: int) -> None:
    category = Category(tenant_id=brand_id, name="Bulk", status="ACTIVE")
    session.add(category)
    await session.flush()
    rows = [
        {"id": uuid.uuid4(), "tenant_id": brand_id, "category_id": category.id, "name": f"Bulk {i}", "slug": f"bulk-{i}", "status": "DRAFT", "is_featured": False}
        for i in range(count)
    ]  # fmt: skip
    for start in range(0, len(rows), 2000):
        await session.execute(insert(Product), rows[start : start + 2000])
    await session.commit()


async def _add_product(platform, brand, name):
    category = (await platform.get("/api/v1/catalogue/categories", headers=brand.headers)).json()["data"][0]
    return await platform.post(
        PRODUCTS,
        json={"category_id": category["id"], "name": name, "status": "DRAFT", "images": [{"url": "https://cdn.example.com/p.jpg", "is_primary": True}]},
        headers=brand.headers,
    )  # fmt: skip


@pytest.mark.parametrize("plan", list(PRODUCT_LIMITS))
async def test_the_product_limit_boundary(plan, platform, session, make_merchant, make_brand):
    limit = PRODUCT_LIMITS[plan]
    brand = await _brand(plan, session, make_merchant, make_brand)
    await _fill_products(session, brand.id, limit - 1)

    last = await _add_product(platform, brand, "The last one allowed")
    over = await _add_product(platform, brand, "One too many")

    assert last.status_code == 201, last.text
    assert over.status_code == 403
    error = over.json()["error"]
    assert error["code"] == "PLAN_LIMIT_REACHED"
    detail = error["details"][0]
    assert (detail["limit"], detail["max"], detail["current"]) == ("products", limit, limit)
    if plan == "BASIC":
        assert detail["upgrade_plan"] == "PRO"


async def test_archived_products_do_not_count_but_restoring_one_does(platform, session, make_merchant, make_brand):
    brand = await _brand("CUSTOM", session, make_merchant, make_brand, "archive")
    await _fill_products(session, brand.id, PRODUCT_LIMITS["CUSTOM"] - 1)
    victim = (await _add_product(platform, brand, "Seasonal")).json()["data"]
    assert (await platform.delete(f"{PRODUCTS}/{victim['id']}", headers=brand.headers)).status_code == 204

    replacement = await _add_product(platform, brand, "Replacement")
    restore = await platform.patch(f"{PRODUCTS}/{victim['id']}", json={"status": "DRAFT"}, headers=brand.headers)

    assert replacement.status_code == 201
    assert restore.status_code == 403 and restore.json()["error"]["code"] == "PLAN_LIMIT_REACHED"


async def _fill_staff(session, brand_id, count: int) -> None:
    for i in range(count):
        session.add(User(
            tenant_id=brand_id, email=f"staff{i}@limits.example.com", phone=f"+9198{i:08d}", name=f"Staff {i}",
            role="STAFF", status="ACTIVE", password_hash="x", is_verified=True,
        ))  # fmt: skip
    await session.commit()


@pytest.mark.parametrize("plan", list(STAFF_LIMITS))
async def test_the_staff_limit_boundary(plan, platform, session, make_merchant, make_brand):
    limit = STAFF_LIMITS[plan]
    brand = await _brand(plan, session, make_merchant, make_brand)
    # The owner is one login; fill up to one below the limit.
    await _fill_staff(session, brand.id, limit - 2) if limit > 1 else None
    first = await make_merchant(f"first-{plan.lower()}@limits.example.com")
    second = await make_merchant(f"second-{plan.lower()}@limits.example.com")
    members = f"/api/v1/brands/{brand.id}/members"

    invite = lambda who: platform.post(members, json={"email": who.account.email, "role": "ORDER_MANAGER"}, headers=brand.owner.headers)  # noqa: E731
    if limit > 1:
        assert (await invite(first)).status_code == 201  # the last login allowed
        over = await invite(second)
    else:
        over = await invite(first)  # Basic: the owner is the only login

    assert over.status_code == 403
    detail = over.json()["error"]["details"][0]
    assert over.json()["error"]["code"] == "PLAN_LIMIT_REACHED"
    assert (detail["limit"], detail["max"], detail["current"]) == ("staff", limit, limit)


async def test_legacy_staff_logins_count_against_the_limit_too(platform, session, make_merchant, make_brand):
    brand = await _brand("PRO", session, make_merchant, make_brand, "legacy")
    await _fill_staff(session, brand.id, 1)  # owner + 1 = Pro's 2

    response = await platform.post(
        "/api/v1/admin/staff",
        json={"name": "Extra", "email": "extra@limits.example.com", "phone": "+919899900001", "password": "Extra-pass-123"},
        headers=brand.headers,
    )

    assert response.status_code == 403 and response.json()["error"]["code"] == "PLAN_LIMIT_REACHED"


async def _fill_looks(platform, session, brand, count: int) -> None:
    """`count` published looks sharing one uploaded cover."""
    product = await create_sellable_product(platform, brand, "Pinned piece")
    draft = (await create_look(platform, brand, "Cover holder", [product["id"]], publish=False)).json()["data"]
    holder = await session.scalar(select(Look).where(Look.id == uuid.UUID(draft["id"])))
    now = datetime.now(timezone.utc)
    for i in range(count):
        session.add(Look(
            tenant_id=brand.id, title=f"Filler {i}", slug=f"filler-{i}", status="PUBLISHED",
            published_at=now - timedelta(days=count - i), cover_asset_id=holder.cover_asset_id,
        ))  # fmt: skip
    await session.commit()
    return product


async def _publish_new_look(platform, brand, product, title):
    return await create_look(platform, brand, title, [product["id"]])


@pytest.mark.parametrize("plan", list(LOOK_LIMITS))
async def test_the_published_lookbook_limit_boundary(plan, platform, session, make_merchant, make_brand):
    limit = LOOK_LIMITS[plan]
    brand = await _brand(plan, session, make_merchant, make_brand)
    product = await _fill_looks(platform, session, brand, limit - 1)

    last = await _publish_new_look(platform, brand, product, "Last allowed")
    over = await _publish_new_look(platform, brand, product, "One too many")
    drafts_still_fine = await create_look(platform, brand, "Saved as draft", [product["id"]], publish=False)

    assert last.status_code == 200, last.text
    assert over.status_code == 403
    detail = over.json()["error"]["details"][0]
    assert over.json()["error"]["code"] == "PLAN_LIMIT_REACHED"
    assert (detail["limit"], detail["max"], detail["current"]) == ("published_looks", limit, limit)
    assert drafts_still_fine.status_code == 201  # drafts and hidden looks don't count


async def test_pro_has_no_lookbooks(platform, session, make_merchant, make_brand):
    brand = await _brand("PRO", session, make_merchant, make_brand)

    refused = await platform.post("/api/v1/admin/looks", json={"title": "On Pro"}, headers=brand.headers)

    assert refused.status_code == 403 and refused.json()["error"]["code"] == "FEATURE_NOT_IN_PLAN"


async def test_a_downgrade_keeps_data_hides_the_newest_extra_looks_and_locks_features(
    platform, session, make_merchant, make_brand
):
    brand = await _brand("CUSTOM", session, make_merchant, make_brand, "downgrade")
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
    product = await _fill_looks(platform, session, brand, 4)  # Filler 0 (oldest) .. Filler 3 (newest)
    await _fill_products(session, brand.id, 120)  # over Basic's 100
    domain = (await platform.post("/api/v1/brand/domains", json={"domain": "shop.downgrade.example"}, headers=brand.headers)).json()["data"]
    from app.tenants.models import TenantDomain

    row = await session.get(TenantDomain, uuid.UUID(domain["id"]))
    row.verified_at = datetime.now(timezone.utc)
    await session.commit()

    await SubscriptionService(session, brand.id).change_plan("BASIC", SubscriptionStatus.ACTIVE)

    published = (await session.scalars(select(Look.title).where(Look.tenant_id == brand.id, Look.status == "PUBLISHED"))).all()
    assert published == []  # Basic has no lookbooks: every look went back to draft, nothing deleted
    assert len((await session.scalars(select(Look).where(Look.tenant_id == brand.id))).all()) == 5
    products = (await platform.get(f"{PRODUCTS}?page_size=1", headers=brand.headers)).json()
    assert products["meta"]["total_items"] >= 121  # every product kept
    assert (await _add_product(platform, brand, "New after downgrade")).status_code == 403
    assert (await platform.get("/api/v1/admin/shipping/provider/account", headers=brand.headers)).status_code == 403
    assert (await platform.get("/api/v1/admin/marketing/campaigns", headers=brand.headers)).status_code == 403
    # The custom domain keeps serving on Basic.
    assert (await platform.get("/api/v1/storefront/resolve", headers={"Host": "shop.downgrade.example"})).status_code == 200

    await SubscriptionService(session, brand.id).change_plan("PRO", SubscriptionStatus.ACTIVE)
    assert (await _add_product(platform, brand, "New after upgrade")).status_code == 201
    await SubscriptionService(session, brand.id).change_plan("CUSTOM", SubscriptionStatus.ACTIVE)
    assert (await platform.get("/api/v1/admin/shipping/provider/account", headers=brand.headers)).status_code == 200
    assert product is not None


async def test_a_basic_store_shows_no_looks_even_ones_still_published(platform, session, make_merchant, make_brand):
    """Looks published before Basic lost lookbooks stay in the database but never reach shoppers."""
    brand = await _brand("CUSTOM", session, make_merchant, make_brand, "basic-looks")
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
    product = await create_sellable_product(platform, brand, "Pinned shirt")
    assert (await create_look(platform, brand, "Old look", [product["id"]])).status_code == 200
    store = {"Host": f"{brand.subdomain}.localhost"}
    assert len((await platform.get("/api/v1/storefront/looks", headers=store)).json()["data"]) == 1

    await SubscriptionService(session, brand.id).change_plan("BASIC", SubscriptionStatus.ACTIVE)
    # As if published before this rule: put it back on the store by hand.
    look = await session.scalar(select(Look).where(Look.tenant_id == brand.id))
    look.status, look.published_at = "PUBLISHED", datetime.now(timezone.utc)
    await session.commit()

    assert (await platform.get("/api/v1/storefront/looks", headers=store)).json()["data"] == []
    assert (await platform.get("/api/v1/storefront/home", headers=store)).json()["data"]["layout"] == "products"
    refused = await platform.post("/api/v1/admin/looks", json={"title": "New on Basic"}, headers=brand.headers)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "FEATURE_NOT_IN_PLAN"
    # Archiving an old look is still allowed on Basic.
    assert (await platform.delete(f"/api/v1/admin/looks/{look.id}", headers=brand.headers)).status_code == 200


async def test_basic_job_features_are_skipped_by_the_background_jobs(session, make_merchant, make_brand):
    from app.subscriptions.constants import Feature
    from app.subscriptions.entitlements import has_feature

    basic = await _brand("BASIC", session, make_merchant, make_brand, "jobs")
    pro = await _brand("PRO", session, make_merchant, make_brand, "jobs")
    custom = await _brand("CUSTOM", session, make_merchant, make_brand, "jobs")

    # Automatic emails are extras: off on Basic and Pro, on for a Custom client who has them.
    for feature in (Feature.ABANDONED_CART_EMAILS, Feature.REVIEW_REQUEST_EMAILS):
        assert await has_feature(session, basic.id, feature) is False
        assert await has_feature(session, pro.id, feature) is False
        assert await has_feature(session, custom.id, feature) is True


async def test_a_trial_gets_no_messages_or_ai_images(session, make_merchant, make_brand):
    from app.subscriptions.constants import Limit
    from app.subscriptions.entitlements import get_entitlements

    from sqlalchemy import update

    from app.subscriptions.models import SubscriptionPlan

    # No plan includes messages or AI right now; give the retired Growth row some.
    await make_brand(await make_merchant("seed@limits.example.com"), "Seed", plan="BASIC")
    await session.execute(
        update(SubscriptionPlan).where(SubscriptionPlan.code == "GROWTH").values(monthly_message_quota=500, monthly_ai_images=10)
    )
    await session.commit()
    trial = await make_brand(await make_merchant("trial@limits.example.com"), "Trial Brand", plan="TRIAL")
    await SubscriptionService(session, trial.id).change_plan("GROWTH", SubscriptionStatus.TRIALING)
    growth = await _brand("GROWTH", session, make_merchant, make_brand, "paid")

    on_trial = await get_entitlements(session, trial.id)
    paid = await get_entitlements(session, growth.id)

    assert (on_trial.limit(Limit.MESSAGES), on_trial.limit(Limit.AI_IMAGES)) == (0, 0)
    assert (paid.limit(Limit.MESSAGES), paid.limit(Limit.AI_IMAGES)) == (500, 10)


async def test_create_product_helper_still_works_on_basic(platform, session, make_merchant, make_brand):
    brand = await _brand("BASIC", session, make_merchant, make_brand, "helper")
    assert (await create_product(platform, brand, "Ordinary"))["name"] == "Ordinary"
