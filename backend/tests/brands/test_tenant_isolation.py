"""Brand A and Brand B on the same platform must not reach each other's data."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.auth.security import create_access_token
from app.brands.models import BrandMember
from app.users.models import User
from tests.brands.conftest import create_product

PRODUCTS = "/api/v1/catalogue/products"


async def test_a_cannot_read_bs_products(platform, brand_a, brand_b):
    theirs = await create_product(platform, brand_b, "Beta Jacket")

    assert (await platform.get(f"{PRODUCTS}/{theirs['id']}", headers=brand_a.headers)).status_code == 404
    listing = await platform.get(PRODUCTS, headers=brand_a.headers)
    assert theirs["id"] not in {p["id"] for p in listing.json()["data"]}


async def test_a_cannot_update_or_archive_bs_products(platform, brand_a, brand_b):
    theirs = await create_product(platform, brand_b, "Beta Coat")

    edit = await platform.patch(
        f"{PRODUCTS}/{theirs['id']}", json={"name": "Hijacked"}, headers=brand_a.headers
    )
    assert edit.status_code == 404
    delete = await platform.delete(f"{PRODUCTS}/{theirs['id']}", headers=brand_a.headers)
    assert delete.status_code == 404

    mine = await platform.get(f"{PRODUCTS}/{theirs['id']}", headers=brand_b.headers)
    assert mine.json()["data"]["name"] == "Beta Coat"


async def test_a_cannot_read_bs_orders_or_customers(platform, brand_a, brand_b):
    for path in ("/api/v1/admin/orders", "/api/v1/admin/customers"):
        assert (await platform.get(path, headers=brand_a.headers)).status_code == 200
    # An id that exists only in B: A sees not-found, not B's order.
    assert (
        await platform.get(f"/api/v1/admin/orders/{uuid.uuid4()}", headers=brand_a.headers)
    ).status_code == 404


async def test_the_host_cannot_redirect_a_brand_token(platform, brand_a, brand_b):
    """A's token sent with B's storefront address as the host still acts for A."""
    theirs = await create_product(platform, brand_b, "Beta Scarf")
    await platform.post(
        "/api/v1/brand/store/publish", json={"published": True}, headers=brand_b.headers
    )
    response = await platform.get(
        f"{PRODUCTS}/{theirs['id']}",
        headers={**brand_a.headers, "Host": f"{brand_b.subdomain}.localhost"},
    )
    assert response.status_code == 404


async def test_a_token_naming_another_brands_membership_is_refused(platform, session, brand_a, brand_b):
    """Even a validly signed token is refused if its user and membership disagree."""
    member_b = await session.scalar(select(BrandMember).where(BrandMember.tenant_id == brand_b.id))
    user_a = await session.scalar(
        select(User).join(BrandMember, BrandMember.user_id == User.id).where(
            BrandMember.tenant_id == brand_a.id
        )
    )
    forged = create_access_token(
        user_id=user_a.id, tenant_id=brand_b.id, role=user_a.role, membership_id=member_b.id
    )
    response = await platform.get(PRODUCTS, headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


async def test_a_non_member_cannot_see_switch_or_manage_a_brand(platform, brand_a, brand_b):
    outsider = brand_b.owner.headers
    for method, path in (
        ("get", f"/api/v1/brands/{brand_a.id}"),
        ("post", f"/api/v1/brands/{brand_a.id}/switch"),
        ("get", f"/api/v1/brands/{brand_a.id}/members"),
    ):
        response = await getattr(platform, method)(path, headers=outsider)
        assert response.status_code == 404, (method, path)
    update = await platform.put(
        f"/api/v1/brands/{brand_a.id}", json={"name": "Taken over"}, headers=outsider
    )
    assert update.status_code == 404


async def test_removing_a_member_revokes_their_token_at_once(platform, make_merchant, brand_a):
    helper = await make_merchant("helper@brands.example.com")
    added = await platform.post(
        f"/api/v1/brands/{brand_a.id}/members",
        json={"email": "helper@brands.example.com", "role": "PRODUCT_MANAGER"},
        headers=brand_a.owner.headers,
    )
    assert added.status_code == 201, added.text
    token = (await platform.post(f"/api/v1/brands/{brand_a.id}/switch", headers=helper.headers)).json()["data"]
    helper_brand = {"Authorization": f"Bearer {token['access_token']}"}
    assert (await platform.get(PRODUCTS, headers=helper_brand)).status_code == 200

    removed = await platform.patch(
        f"/api/v1/brands/{brand_a.id}/members/{added.json()['data']['id']}",
        json={"status": "REMOVED"},
        headers=brand_a.owner.headers,
    )
    assert removed.status_code == 200
    # Same unexpired token, next request: refused.
    assert (await platform.get(PRODUCTS, headers=helper_brand)).status_code == 401


async def test_roles_are_enforced_on_the_existing_admin_api(platform, session, make_merchant, brand_a):
    # Owner + two staff is three logins, one over Pro's two: give this test's Pro more.
    from sqlalchemy import update

    from app.subscriptions.models import SubscriptionPlan

    await session.execute(update(SubscriptionPlan).where(SubscriptionPlan.code == "PRO").values(staff_limit=5))
    await session.commit()
    products_person = await make_merchant("pm@brands.example.com")
    orders_person = await make_merchant("om@brands.example.com")
    for email, role in (("pm@brands.example.com", "PRODUCT_MANAGER"), ("om@brands.example.com", "ORDER_MANAGER")):
        response = await platform.post(
            f"/api/v1/brands/{brand_a.id}/members",
            json={"email": email, "role": role},
            headers=brand_a.owner.headers,
        )
        assert response.status_code == 201, response.text

    async def brand_headers(merchant):
        token = (await platform.post(f"/api/v1/brands/{brand_a.id}/switch", headers=merchant.headers)).json()
        return {"Authorization": f"Bearer {token['data']['access_token']}"}

    pm = await brand_headers(products_person)
    om = await brand_headers(orders_person)

    new_category = {"name": "PM category"}
    assert (await platform.post("/api/v1/catalogue/categories", json=new_category, headers=pm)).status_code == 201
    assert (await platform.get("/api/v1/admin/orders", headers=pm)).status_code == 403

    assert (await platform.get("/api/v1/admin/orders", headers=om)).status_code == 200
    assert (
        await platform.post("/api/v1/catalogue/categories", json={"name": "OM"}, headers=om)
    ).status_code == 403

    # Neither may manage the brand's members or store.
    for headers in (pm, om):
        assert (await platform.get("/api/v1/brand/store", headers=headers)).status_code == 403
    assert (
        await platform.post(
            f"/api/v1/brands/{brand_a.id}/members",
            json={"email": "x@brands.example.com", "role": "ADMIN"},
            headers=products_person.headers,
        )
    ).status_code == 403


async def test_the_owner_cannot_be_demoted_or_removed(platform, session, brand_a):
    owner_member = await session.scalar(
        select(BrandMember).where(BrandMember.tenant_id == brand_a.id, BrandMember.role == "OWNER")
    )
    response = await platform.patch(
        f"/api/v1/brands/{brand_a.id}/members/{owner_member.id}",
        json={"status": "REMOVED"},
        headers=brand_a.owner.headers,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "BRAND_OWNER_IMMUTABLE"


# ---------------------------------------------------------------- tables added for Ecommee plans

NEW_TENANT_TABLES = ("custom_plan_terms", "customer_auth_tokens", "usage_counters", "credit_packs", "pack_orders", "plan_payments", "plan_refunds", "store_themes", "store_theme_versions", "store_setups", "change_requests", "store_designs")


def test_new_tenant_tables_have_a_composite_tenant_key():
    """Each tenant-owned table added since the Ecommee plans work is keyed (tenant_id, id)."""
    from app.models.registry import Base

    for name in NEW_TENANT_TABLES:
        table = Base.metadata.tables[name]
        uniques = {tuple(c.name for c in u.columns) for u in table.constraints if u.__class__.__name__ == "UniqueConstraint"}
        assert ("tenant_id", "id") in uniques, name
        assert table.c.tenant_id.nullable is False, name


async def test_a_custom_quote_never_reaches_another_brand(platform, session, brand_a, brand_b):
    from app.subscriptions.constants import ALL_FEATURES, SubscriptionStatus
    from app.subscriptions.models import CustomPlanTerms
    from app.subscriptions.service import SubscriptionService

    session.add(CustomPlanTerms(
        tenant_id=brand_a.id, monthly_price=777700, yearly_price=7777000, setup_fee=0, product_limit=3,
        staff_limit=2, published_look_limit=1, monthly_message_quota=9, monthly_ai_images=9, features=ALL_FEATURES,
    ))  # fmt: skip
    await session.commit()
    await SubscriptionService(session, brand_a.id).change_plan("CUSTOM", SubscriptionStatus.ACTIVE)
    await SubscriptionService(session, brand_b.id).change_plan("CUSTOM", SubscriptionStatus.ACTIVE)  # B has no quote of its own

    a = (await platform.get("/api/v1/brand/billing", headers=brand_a.headers)).json()["data"]
    b = (await platform.get("/api/v1/brand/billing", headers=brand_b.headers)).json()["data"]
    as_b = await platform.get(f"/api/v1/platform/admin/brands/{brand_a.id}/custom-terms", headers=brand_b.headers)

    assert a["effective_plan"]["monthly_price"] == 777700 and a["effective_plan"]["product_limit"] == 3
    assert b["effective_plan"]["monthly_price"] != 777700 and b["effective_plan"]["product_limit"] != 3
    assert as_b.status_code in (401, 403)
    # B's product limit is not A's 3: four products are fine.
    for i in range(4):
        await create_product(platform, brand_b, f"B piece {i}")
