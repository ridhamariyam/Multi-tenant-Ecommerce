"""Store sign-up on ecommee.online: answers saved step by step, checked on submit, then held for review."""

from __future__ import annotations

import copy

from tests.brands.test_billing import razorpay_billing  # noqa: F401  (fixture)

APP = "/api/v1/brand/application"
BILLING = "/api/v1/brand/billing"


def product(n: int) -> dict:
    return {"name": f"Shirt {n}", "price": 799, "photo_url": f"https://cdn.example.com/p{n}.jpg", "category": "Shirts"}


COMPLETE = {
    "shop": {"town": "Konni", "instagram": "https://www.instagram.com/example"},
    "look": {"logo_url": "https://cdn.example.com/logo.png", "color": "#5F259F", "tagline": "Style for all", "about": "Since 2013."},
    "catalogue": {"categories": ["Shirts", "Jeans"], "products": [product(n) for n in range(3)]},
    "delivery": {
        "area": "All of Kerala", "charge": 100, "days": "5 days", "cod": False, "returns": "No returns or exchanges",
        "address": "YMCA Building, Konni", "support_whatsapp": "+919446113511", "razorpay_ready": True,
    },
}  # fmt: skip


async def _new(platform, make_merchant, make_brand, email):
    return await make_brand(await make_merchant(email), "Signup Shop", plan="TRIAL")


async def test_answers_are_saved_step_by_step_and_merged(platform, make_merchant, make_brand):
    brand = await _new(platform, make_merchant, make_brand, "steps@onboard.example.com")
    assert (await platform.get(APP, headers=brand.headers)).json()["data"] is None

    await platform.put(APP, json={"answers": {"shop": COMPLETE["shop"]}}, headers=brand.headers)
    saved = await platform.put(APP, json={"answers": {"look": COMPLETE["look"]}, "plan_code": "BASIC"}, headers=brand.headers)

    data = saved.json()["data"]
    assert saved.status_code == 200, saved.text
    assert data["status"] == "DRAFT" and data["plan_code"] == "BASIC" and data["billing_period"] == "monthly"
    assert data["answers"]["shop"]["town"] == "Konni" and data["answers"]["look"]["logo_url"].endswith("logo.png")
    assert "Products: add at least 3 products" in data["missing"]


async def test_submit_names_the_step_that_is_missing(platform, make_merchant, make_brand):
    brand = await _new(platform, make_merchant, make_brand, "missing@onboard.example.com")
    answers = copy.deepcopy(COMPLETE)
    answers["look"]["logo_url"] = ""
    await platform.put(APP, json={"answers": answers, "plan_code": "BASIC"}, headers=brand.headers)

    response = await platform.post(f"{APP}/submit", headers=brand.headers)

    assert response.status_code == 400
    assert "Look: add your logo" in response.json()["message"]


async def test_basic_takes_at_most_five_products_and_each_needs_a_photo(platform, make_merchant, make_brand):
    brand = await _new(platform, make_merchant, make_brand, "limits@onboard.example.com")
    answers = copy.deepcopy(COMPLETE)
    answers["catalogue"]["products"] = [product(n) for n in range(6)]
    answers["catalogue"]["products"][0]["photo_url"] = ""
    saved = (await platform.put(APP, json={"answers": answers, "plan_code": "BASIC"}, headers=brand.headers)).json()["data"]

    assert "Products: Basic includes up to 5 products" in saved["missing"]
    assert "Products: add a photo, name and price for every product" in saved["missing"]


async def test_only_a_plan_on_sale_can_be_chosen(platform, make_merchant, make_brand):
    brand = await _new(platform, make_merchant, make_brand, "plans@onboard.example.com")
    # Custom is quoted by the team, never chosen at sign-up.
    refused = await platform.put(APP, json={"plan_code": "CUSTOM"}, headers=brand.headers)

    assert refused.status_code == 422, refused.text
    assert (await platform.get(APP, headers=brand.headers)).json()["data"] is None

    # Basic and Pro are on sale.
    chosen = await platform.put(APP, json={"plan_code": "PRO"}, headers=brand.headers)
    assert chosen.status_code == 200, chosen.text


async def test_a_complete_application_is_submitted_and_then_locked(platform, make_merchant, make_brand):
    brand = await _new(platform, make_merchant, make_brand, "complete@onboard.example.com")
    await platform.put(APP, json={"answers": COMPLETE, "plan_code": "BASIC", "billing_period": "yearly"}, headers=brand.headers)

    submitted = await platform.post(f"{APP}/submit", headers=brand.headers)
    edit = await platform.put(APP, json={"answers": {"shop": {"town": "Elsewhere"}}}, headers=brand.headers)

    assert submitted.status_code == 200, submitted.text
    data = submitted.json()["data"]
    assert data["status"] == "SUBMITTED" and data["missing"] == [] and data["submitted_at"]
    assert edit.status_code == 409


async def test_changes_asked_reopens_the_application(platform, session, make_merchant, make_brand):
    from sqlalchemy import select

    from app.onboarding.models import StoreApplication

    brand = await _new(platform, make_merchant, make_brand, "changes@onboard.example.com")
    await platform.put(APP, json={"answers": COMPLETE, "plan_code": "BASIC"}, headers=brand.headers)
    await platform.post(f"{APP}/submit", headers=brand.headers)
    row = await session.scalar(select(StoreApplication).where(StoreApplication.tenant_id == brand.id))
    row.status, row.review_note = "CHANGES_REQUESTED", "Please send a clearer logo."
    await session.commit()

    edit = await platform.put(APP, json={"answers": {"look": {**COMPLETE["look"], "logo_url": "https://cdn.example.com/logo2.png"}}}, headers=brand.headers)
    again = await platform.post(f"{APP}/submit", headers=brand.headers)

    assert edit.status_code == 200 and edit.json()["data"]["review_note"] == "Please send a clearer logo."
    assert again.json()["data"]["status"] == "SUBMITTED"


async def test_paying_at_sign_up_charges_now_with_the_setup_fee(platform, make_merchant, make_brand, razorpay_billing):  # noqa: F811
    brand = await _new(platform, make_merchant, make_brand, "paynow@onboard.example.com")
    await platform.put(APP, json={"answers": COMPLETE, "plan_code": "BASIC"}, headers=brand.headers)

    started = (await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]

    # Not open yet: one payment for the setup fee and first month, which starts at go-live. No subscription yet.
    order = next(c for c in razorpay_billing if c[1] == "/orders")
    assert order[2]["amount"] == started["amount"] == 69900 + 50000
    assert (started["setup_fee"], started["first_month"]) == (50000, 69900)
    assert not [c for c in razorpay_billing if c[1] == "/subscriptions"]


async def test_a_store_that_is_already_open_cannot_start_a_sign_up(platform, session, make_merchant, make_brand):
    from datetime import datetime, timezone

    from sqlalchemy import select

    from app.stores.models import Store

    brand = await _new(platform, make_merchant, make_brand, "open@onboard.example.com")
    store = await session.scalar(select(Store).where(Store.tenant_id == brand.id))
    store.published, store.published_at = True, datetime.now(timezone.utc)
    await session.commit()

    response = await platform.put(APP, json={"answers": {"shop": COMPLETE["shop"]}}, headers=brand.headers)

    assert response.status_code == 409
    assert "already open" in response.json()["message"]
    assert (await platform.get(APP, headers=brand.headers)).json()["data"] is None


async def test_the_sign_up_says_whether_it_is_paid(platform, make_merchant, make_brand):
    brand = await _new(platform, make_merchant, make_brand, "unpaid@onboard.example.com")

    saved = await platform.put(APP, json={"answers": COMPLETE, "plan_code": "BASIC"}, headers=brand.headers)

    assert saved.json()["data"]["paid"] is False


async def test_a_price_must_be_a_real_number(platform, make_merchant, make_brand):
    brand = await _new(platform, make_merchant, make_brand, "infinity@onboard.example.com")
    answers = copy.deepcopy(COMPLETE)
    answers["catalogue"]["products"][0]["price"] = "Infinity"
    answers["delivery"]["charge"] = "NaN"

    data = (await platform.put(APP, json={"answers": answers, "plan_code": "BASIC"}, headers=brand.headers)).json()["data"]

    assert "Products: add a photo, name and price for every product" in data["missing"]
    assert "Delivery & payments: enter your delivery charge" in data["missing"]
