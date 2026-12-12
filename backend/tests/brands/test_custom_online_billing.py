"""A Custom-priced brand (e.g. Basic at a special price) can pay its own price online through Razorpay."""

from __future__ import annotations

from sqlalchemy import select

from app.subscriptions.models import BrandSubscription, SubscriptionPlan
from tests.brands.test_billing import _signed, razorpay_billing  # noqa: F401  (fixture)

ADMIN = "/api/v1/platform/admin"
BILLING = "/api/v1/brand/billing"
BASIC_AT_699 = {
    "monthly_price": 69900, "yearly_price": 699000, "setup_fee": 50000, "product_limit": 50,
    "staff_limit": 1, "published_look_limit": 0, "monthly_message_quota": 0, "monthly_ai_images": 0,
    "features": {}, "note": "Special price",
}  # fmt: skip


async def _custom_brand(platform, make_merchant, make_brand, email="special@brands.example.com"):
    admin = await make_merchant(f"ops-{email}", platform_admin=True)
    brand = await make_brand(await make_merchant(email), "Special Brand", plan="TRIAL")
    assert (await platform.put(f"{ADMIN}/brands/{brand.id}/custom-terms", json=BASIC_AT_699, headers=admin.headers)).status_code == 200
    assigned = await platform.put(f"{ADMIN}/brands/{brand.id}/plan", json={"plan_code": "CUSTOM", "billing_period": "monthly"}, headers=admin.headers)
    assert assigned.status_code == 200, assigned.text
    return brand, admin


async def test_a_custom_brand_pays_its_own_price_online(platform, session, make_merchant, make_brand, razorpay_billing):  # noqa: F811
    brand, _ = await _custom_brand(platform, make_merchant, make_brand)

    started = await platform.post(f"{BILLING}/checkout", json={"plan_code": "CUSTOM"}, headers=brand.headers)

    assert started.status_code == 200, started.text
    data = started.json()["data"]
    plan_call = next(c for c in razorpay_billing if c[1] == "/plans")
    create = next(c for c in razorpay_billing if c[1] == "/subscriptions")
    assert plan_call[2]["item"]["amount"] == 69900 and plan_call[2]["period"] == "monthly"
    assert plan_call[2]["notes"]["tenant_id"] == str(brand.id)
    assert data["amount"] == 69900 and data["setup_fee"] == 50000 and data["first_charge"] == 119900
    assert create[2]["addons"][0]["item"]["amount"] == 50000
    # The shared Custom plan row never caches one brand's Razorpay plan.
    custom = await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == "CUSTOM"))
    await session.refresh(custom)
    assert custom.razorpay_plan_id is None

    confirmed = await platform.post(f"{BILLING}/confirm", json=_signed("pay_9", data["subscription_id"]), headers=brand.headers)
    assert confirmed.status_code == 200, confirmed.text
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))
    await session.refresh(sub)
    assert sub.plan_id == custom.id and sub.billing_provider == "razorpay"


async def test_a_new_custom_price_is_charged_on_the_next_checkout(platform, make_merchant, make_brand, razorpay_billing):  # noqa: F811
    brand, admin = await _custom_brand(platform, make_merchant, make_brand, "reprice@brands.example.com")
    await platform.post(f"{BILLING}/checkout", json={"plan_code": "CUSTOM"}, headers=brand.headers)
    await platform.put(f"{ADMIN}/brands/{brand.id}/custom-terms", json={**BASIC_AT_699, "monthly_price": 59900}, headers=admin.headers)

    await platform.post(f"{BILLING}/checkout", json={"plan_code": "CUSTOM"}, headers=brand.headers)

    amounts = [c[2]["item"]["amount"] for c in razorpay_billing if c[1] == "/plans"]
    assert amounts == [69900, 59900]


async def test_only_a_brand_on_custom_can_check_out_custom(platform, make_merchant, make_brand, razorpay_billing):  # noqa: F811
    brand = await make_brand(await make_merchant("plain@brands.example.com"), "Plain Brand", plan="TRIAL")

    response = await platform.post(f"{BILLING}/checkout", json={"plan_code": "CUSTOM"}, headers=brand.headers)

    assert response.status_code in (400, 422)
    assert not [c for c in razorpay_billing if c[1] in ("/plans", "/subscriptions")]
