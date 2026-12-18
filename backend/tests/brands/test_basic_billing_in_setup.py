"""Basic stores with a Pro tool switched on, and stores in setup (2026-12-18).

- A Basic store the team gave coupons (a per-store override) is still on Basic
  terms: the simple console and the Basic billing page.
- A store in setup (the team is building it; first month after the client's
  review) cannot start any checkout: no plan, no Pro, no pack. The API refuses
  it, not only the button. Once the team moves it to Review, the first month
  can be paid; Pro still goes through the team while self-upgrade is off.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.lifecycle import service as lifecycle
from app.subscriptions import billing
from app.subscriptions.models import BrandSubscription
from tests.brands.test_billing import razorpay_billing  # noqa: F401

BILLING = "/api/v1/brand/billing"


@pytest.fixture
def no_razorpay(monkeypatch):
    async def no_call(method, path, body=None):
        raise AssertionError(f"Razorpay must not be called: {method} {path}")

    monkeypatch.setattr(billing, "_call", no_call)


async def _sub(session, brand) -> BrandSubscription:
    return await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))


async def _in_setup(session, make_merchant, make_brand, email: str):
    """A store billed by hand with its setup fee paid, that the team is building."""
    brand = await make_brand(await make_merchant(email), "Setup Co " + email[:6], plan="TRIAL")
    sub = await _sub(session, brand)
    sub.setup_fee_paid_at = datetime.now(timezone.utc) - timedelta(days=1)
    await session.commit()
    await lifecycle.start_setup(session, brand.id, sub.setup_fee_paid_at)
    await session.commit()
    return brand


# ------------------------------------------------- Basic with an override


async def test_a_basic_store_with_coupons_switched_on_is_still_basic(platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("basic-coupons@terms.example.com"), "Basic Coupons Co", plan="BASIC", features=("coupons",))

    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    brands = (await platform.get("/api/v1/brands/me", headers=brand.owner.headers)).json()["data"]

    assert data["is_basic"] is True
    assert "coupons" in data["enabled_features"]  # the override still works
    assert [b["basic"] for b in brands if b["brand"]["id"] == str(brand.id)] == [True]


async def test_a_pro_store_is_not_basic(platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("pro-terms@terms.example.com"), "Pro Terms Co", plan="PRO")

    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]

    assert data["is_basic"] is False


async def test_a_basic_store_with_a_pro_tool_switched_off_is_still_basic(platform, make_merchant, make_brand, session):
    brand = await make_brand(await make_merchant("basic-off@terms.example.com"), "Basic Off Co", plan="BASIC")
    sub = await _sub(session, brand)
    sub.feature_overrides = {"powered_by_footer": False, "whatsapp_order_button": False, "coupons": True}
    await session.commit()

    assert (await platform.get(BILLING, headers=brand.headers)).json()["data"]["is_basic"] is True


# ------------------------------------------------- stores in setup


async def test_a_store_in_setup_cannot_start_any_checkout(platform, session, make_merchant, make_brand, put_on_sale, no_razorpay):
    await put_on_sale("PRO")
    brand = await _in_setup(session, make_merchant, make_brand, "closed@setup.example.com")

    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    attempts = [
        await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC", "billing_period": "monthly"}, headers=brand.headers),
        await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC", "billing_period": "yearly"}, headers=brand.headers),
        await platform.post(f"{BILLING}/checkout", json={"plan_code": "PRO", "billing_period": "monthly"}, headers=brand.headers),
        await platform.post(f"{BILLING}/packs/MESSAGES_1000/checkout", headers=brand.headers),
    ]

    assert data["in_setup"] is True and data["checkout_open"] is False and data["is_basic"] is True
    for refused in attempts:
        assert refused.status_code == 400, refused.text
        assert refused.json()["error"]["code"] == "STORE_IN_SETUP"
        assert "after you've reviewed it" in refused.json()["error"]["message"]


async def test_a_store_in_setup_with_coupons_is_closed_too(platform, session, make_merchant, make_brand, put_on_sale, no_razorpay):
    """Camaleon's case: in setup, on Basic, coupons switched on by the team."""
    await put_on_sale("PRO")
    brand = await _in_setup(session, make_merchant, make_brand, "camlike@setup.example.com")
    sub = await _sub(session, brand)
    sub.feature_overrides = {"coupons": True, "powered_by_footer": False, "whatsapp_order_button": False}
    await session.commit()

    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    pro = await platform.post(f"{BILLING}/checkout", json={"plan_code": "PRO", "billing_period": "monthly"}, headers=brand.headers)

    assert data["is_basic"] is True and data["checkout_open"] is False
    assert pro.status_code == 400 and pro.json()["error"]["code"] == "STORE_IN_SETUP"


async def test_after_the_review_the_first_month_can_be_paid_but_pro_goes_through_the_team(
    platform, session, make_merchant, make_brand, put_on_sale, razorpay_billing, monkeypatch  # noqa: F811
):
    await put_on_sale("PRO")
    monkeypatch.setattr(get_settings(), "merchant_self_upgrade", False)
    brand = await _in_setup(session, make_merchant, make_brand, "review@setup.example.com")
    await lifecycle.set_stage(session, brand.id, "REVIEW")
    await session.commit()

    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    pro = await platform.post(f"{BILLING}/checkout", json={"plan_code": "PRO", "billing_period": "monthly"}, headers=brand.headers)
    basic = await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC", "billing_period": "monthly"}, headers=brand.headers)

    assert data["checkout_open"] is True
    assert pro.status_code == 400 and "WhatsApp" in pro.json()["error"]["message"]
    assert basic.status_code == 200, basic.text


async def test_a_self_registered_trial_without_a_setup_fee_can_still_choose_basic(platform, make_merchant, make_brand, razorpay_billing):  # noqa: F811
    brand = await make_brand(await make_merchant("selfpay@setup.example.com"), "Self Pay Co", plan="TRIAL")

    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    basic = await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC", "billing_period": "monthly"}, headers=brand.headers)

    assert data["in_setup"] is False and data["checkout_open"] is True
    assert basic.status_code == 200, basic.text


async def test_a_paid_store_is_not_affected(platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("paid@setup.example.com"), "Paid Co", plan="BASIC")

    assert (await platform.get(BILLING, headers=brand.headers)).json()["data"]["checkout_open"] is True
