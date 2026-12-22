"""Basic/Growth/Pro plans, the free Basic trial, pausing, and paying with Razorpay Subscriptions (faked)."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.subscriptions import billing
from app.subscriptions.models import BrandSubscription
from app.subscriptions.constants import DEFAULT_PLANS
from tests.brands.conftest import create_product

BILLING = "/api/v1/brand/billing"
DOMAINS = "/api/v1/brand/domains"
ADMIN = "/api/v1/platform/admin"
KEY_SECRET = "platform-key-secret"
WEBHOOK_SECRET = "billing-webhook-secret"


@pytest.fixture
def razorpay_billing(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_Platform1")
    monkeypatch.setattr(settings, "razorpay_key_secret", KEY_SECRET)
    monkeypatch.setattr(settings, "razorpay_billing_webhook_secret", WEBHOOK_SECRET)
    calls: list[tuple[str, str, dict | None]] = []
    subs: dict[str, dict] = {}

    async def fake_call(method, path, body=None):
        calls.append((method, path, body))
        if path == "/plans":
            return {"id": f"plan_{body['notes']['plan_code']}"}
        if path == "/orders":
            return {"id": "order_1", **body}
        if method == "POST" and path == "/subscriptions":
            sub_id = f"sub_{len(subs) + 1}"
            subs[sub_id] = {"id": sub_id, "notes": body["notes"], "start_at": body.get("start_at"), "short_url": "https://rzp.io/x"}
            return subs[sub_id]
        if method == "GET" and path.startswith("/subscriptions/"):
            return subs[path.split("/")[2]]
        if path.endswith("/cancel"):
            return {"id": path.split("/")[2], "status": "cancelled"}
        raise AssertionError(path)

    monkeypatch.setattr(billing, "_call", fake_call)
    return calls


def _signed(payment_id: str, sub_id: str) -> dict:
    sig = hmac.new(KEY_SECRET.encode(), f"{payment_id}|{sub_id}".encode(), hashlib.sha256).hexdigest()
    return {"razorpay_payment_id": payment_id, "razorpay_subscription_id": sub_id, "razorpay_signature": sig}


async def _webhook(platform, event: str, sub_id: str, **entity):
    body = json.dumps({"event": event, "payload": {"subscription": {"entity": {"id": sub_id, **entity}}}}).encode()
    sig = hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return await platform.post(
        "/api/v1/billing/razorpay/webhook", content=body,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": sig},
    )


RESOLVE = "/api/v1/storefront/resolve"


def at(brand) -> dict:
    return {"Host": f"{brand.subdomain}.localhost"}


async def _publish(platform, brand) -> None:
    r = await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
    assert r.status_code == 200, r.text


async def _expire_trial(session, brand) -> None:
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))
    sub.current_period_start = datetime.now(timezone.utc) - timedelta(days=15)
    sub.current_period_end = datetime.now(timezone.utc) - timedelta(minutes=1)
    await session.commit()


async def test_a_new_brand_starts_a_7_day_basic_trial(platform, make_merchant, make_brand):
    # Requirement 2026-11-21: 7-day trial (was 14), three public plans at final
    # prices with no GST on top (was Basic ₹4,999 / Pro ₹8,999 + 18% GST).
    brand = await make_brand(await make_merchant("new@brands.example.com"), "New Brand", plan="TRIAL")
    await _publish(platform, brand)

    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]

    assert data["plan"]["code"] == "BASIC" and data["subscription"]["status"] == "TRIALING"
    assert data["subscription"]["billing_provider"] == "manual"  # no payment details needed
    assert data["trial_days_left"] == 7 and data["paused"] is False
    # Requirement 2026-12-12 (revised): Basic ₹699 + ₹500 setup, Pro ₹1,699 + ₹999 setup; yearly is
    # eleven months (the December offer ended early, 19 Dec 2026); Growth hidden. Only Basic is on sale for now.
    assert [p["code"] for p in data["plans"]] == ["BASIC", "PRO"]
    basic = data["plans"][0]
    assert (basic["monthly_price"], basic["yearly_price"], basic["setup_fee"]) == (69900, 768900, 50000)
    pro = next(p for p in DEFAULT_PLANS if p["code"] == "PRO")
    assert (pro["monthly_price"], pro["yearly_price"], pro["setup_fee"], pro["is_public"]) == (149900, 1648900, 150000, True)
    assert data["tax_percent"] == "0.00"
    # The AI studio is coming soon: on no plan on sale (2026-12-12).
    assert basic["features"]["ai_studio"] is False and pro["features"]["ai_studio"] is False
    assert (await platform.get(RESOLVE, headers=at(brand))).status_code == 200


async def test_an_unpaid_trial_pauses_the_store_but_not_the_console(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("lapse@brands.example.com"), "Lapse Brand", plan="TRIAL")
    await _publish(platform, brand)
    await _expire_trial(session, brand)

    public = await platform.get(RESOLVE, headers=at(brand))
    staff_preview = await platform.get(RESOLVE, headers={**at(brand), **brand.headers})
    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    orders = await platform.get("/api/v1/admin/orders", headers=brand.headers)

    # A paused store answers STORE_PAUSED, so the storefront shows "temporarily unavailable".
    assert public.status_code == 404 and public.json()["error"]["code"] == "STORE_PAUSED"
    assert staff_preview.status_code == 200
    assert data["paused"] is True and data["subscription"]["lapsed"] is True
    assert orders.status_code == 200  # existing orders stay manageable


async def test_the_product_limit_is_enforced(platform, session, make_merchant, make_brand):
    from app.subscriptions.models import SubscriptionPlan

    brand = await make_brand(await make_merchant("tiny@brands.example.com"), "Tiny Brand", plan="TRIAL")
    basic = await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == "BASIC"))
    basic.product_limit = 1
    await session.commit()

    await create_product(platform, brand, "First")
    category = (await platform.get("/api/v1/catalogue/categories", headers=brand.headers)).json()["data"][0]
    second = await platform.post(
        "/api/v1/catalogue/products",
        json={"category_id": category["id"], "name": "Second", "status": "DRAFT",
              "images": [{"url": "https://cdn.example.com/p.jpg", "is_primary": True}]},
        headers=brand.headers,
    )  # fmt: skip

    assert second.status_code == 403
    assert second.json()["error"]["code"] == "PLAN_LIMIT_REACHED"


async def test_the_team_limit_is_enforced(platform, session, make_merchant, make_brand):
    from app.subscriptions.models import SubscriptionPlan

    owner = await make_merchant("solo@brands.example.com")
    brand = await make_brand(owner, "Solo Brand", plan="TRIAL")
    basic = await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == "BASIC"))
    basic.staff_limit = 1
    await session.commit()
    await make_merchant("helper@brands.example.com")

    response = await platform.post(
        f"/api/v1/brands/{brand.id}/members", json={"email": "helper@brands.example.com", "role": "ORDER_MANAGER"},
        headers=owner.headers,
    )

    assert response.status_code == 403 and response.json()["error"]["code"] == "PLAN_LIMIT_REACHED"


async def test_basic_has_no_ai_studio(session, make_merchant, make_brand):
    from app.core.exceptions import PermissionDeniedError
    from app.subscriptions.service import SubscriptionService

    brand = await make_brand(await make_merchant("noai@brands.example.com"), "No AI", plan="TRIAL")

    with pytest.raises(PermissionDeniedError):
        await SubscriptionService(session, brand.id).require_feature("ai_studio")


async def test_paying_during_the_trial_charges_from_its_end_at_the_list_price(
    platform, session, make_merchant, make_brand, razorpay_billing
):
    brand = await make_brand(await make_merchant("early@brands.example.com"), "Early Brand", plan="TRIAL")
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))
    trial_end = int(sub.current_period_end.timestamp())

    started = (await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]
    plan_call = next(c for c in razorpay_billing if c[1] == "/plans")
    create = next(c for c in razorpay_billing if c[1] == "/subscriptions")

    # No tax is added while the platform's plan tax setting is 0% (was +18% GST).
    assert plan_call[2]["item"]["amount"] == 69900  # Basic, ₹699
    assert started["amount"] == 69900 and started["amount_before_tax"] == 69900
    assert started["setup_fee"] == 50000 and started["first_charge"] == 119900
    assert create[2]["start_at"] == trial_end and started["trial_days"] in (6, 7)
    assert create[2]["notes"]["tenant_id"] == str(brand.id)

    forged = {**_signed("pay_1", started["subscription_id"]), "razorpay_signature": "0" * 64}
    assert (await platform.post(f"{BILLING}/confirm", json=forged, headers=brand.headers)).status_code == 400
    confirmed = await platform.post(f"{BILLING}/confirm", json=_signed("pay_1", started["subscription_id"]), headers=brand.headers)
    data = confirmed.json()["data"]
    assert confirmed.status_code == 200, confirmed.text
    assert data["subscription"]["status"] == "TRIALING" and data["subscription"]["billing_provider"] == "razorpay"

    # Trial over, Razorpay's first charge not reported yet: still open (grace).
    await _expire_trial(session, brand)
    assert (await platform.get(BILLING, headers=brand.headers)).json()["data"]["paused"] is False

    now = int(time.time())
    assert (await _webhook(platform, "subscription.charged", started["subscription_id"], current_start=now, current_end=now + 30 * 86400)).json()["data"]["result"] == "applied"
    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    assert data["subscription"]["status"] == "ACTIVE" and data["paused"] is False


async def test_paying_after_the_trial_reopens_the_store(platform, session, make_merchant, make_brand, razorpay_billing, put_on_sale):
    await put_on_sale("PRO")
    brand = await make_brand(await make_merchant("late@brands.example.com"), "Late Brand", plan="TRIAL")
    await _publish(platform, brand)
    await _expire_trial(session, brand)
    assert (await platform.get(RESOLVE, headers=at(brand))).status_code == 404

    started = (await platform.post(f"{BILLING}/checkout", json={"plan_code": "PRO"}, headers=brand.headers)).json()["data"]
    create = next(c for c in razorpay_billing if c[1] == "/subscriptions")
    confirmed = await platform.post(f"{BILLING}/confirm", json=_signed("pay_1", started["subscription_id"]), headers=brand.headers)

    assert "start_at" not in create[2] and started["trial_days"] == 0  # charged now
    assert confirmed.json()["data"]["subscription"]["status"] == "ACTIVE"
    assert confirmed.json()["data"]["plan"]["code"] == "PRO"
    assert (await platform.get(RESOLVE, headers=at(brand))).status_code == 200


async def test_failed_renewals_keep_the_store_open_during_grace_then_cancellation_pauses_it(
    platform, session, make_merchant, make_brand, razorpay_billing
):
    brand = await make_brand(await make_merchant("renew@brands.example.com"), "Renew Brand", plan="TRIAL")
    await _publish(platform, brand)
    await _expire_trial(session, brand)
    started = (await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]
    await platform.post(f"{BILLING}/confirm", json=_signed("pay_1", started["subscription_id"]), headers=brand.headers)

    await _webhook(platform, "subscription.halted", started["subscription_id"])
    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    assert data["subscription"]["status"] == "PAST_DUE" and data["paused"] is False

    await _webhook(platform, "subscription.cancelled", started["subscription_id"])
    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    assert data["subscription"]["status"] == "CANCELLED" and data["paused"] is True
    assert data["plan"]["code"] == "BASIC"  # nothing downgraded or deleted
    assert (await platform.get(RESOLVE, headers=at(brand))).status_code == 404


async def test_cancelling_during_the_trial_keeps_the_trial(platform, session, make_merchant, make_brand, razorpay_billing):
    brand = await make_brand(await make_merchant("undo@brands.example.com"), "Undo Brand", plan="TRIAL")
    started = (await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]
    await platform.post(f"{BILLING}/confirm", json=_signed("pay_1", started["subscription_id"]), headers=brand.headers)

    cancelled = await platform.post(f"{BILLING}/cancel", headers=brand.headers)

    data = cancelled.json()["data"]
    assert ("POST", f"/subscriptions/{started['subscription_id']}/cancel", {"cancel_at_cycle_end": 0}) in razorpay_billing
    assert data["subscription"]["status"] == "TRIALING" and data["subscription"]["billing_provider"] == "manual"
    assert data["paused"] is False and data["trial_days_left"] >= 6  # the 7-day trial runs on


async def test_switching_plans_cancels_the_old_subscription(platform, session, make_merchant, make_brand, razorpay_billing, put_on_sale):
    await put_on_sale("PRO")
    brand = await make_brand(await make_merchant("again@brands.example.com"), "Again Brand", plan="TRIAL")
    first = (await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]
    await platform.post(f"{BILLING}/confirm", json=_signed("pay_1", first["subscription_id"]), headers=brand.headers)

    second = (await platform.post(f"{BILLING}/checkout", json={"plan_code": "PRO"}, headers=brand.headers)).json()["data"]
    await platform.post(f"{BILLING}/confirm", json=_signed("pay_2", second["subscription_id"]), headers=brand.headers)

    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    assert data["plan"]["code"] == "PRO"
    assert ("POST", f"/subscriptions/{first['subscription_id']}/cancel", {"cancel_at_cycle_end": 0}) in razorpay_billing


async def test_a_subscription_cannot_be_confirmed_by_another_brand(platform, make_merchant, make_brand, razorpay_billing):
    a = await make_brand(await make_merchant("a1@brands.example.com"), "A One", plan="TRIAL")
    b = await make_brand(await make_merchant("b1@brands.example.com"), "B One", plan="TRIAL")
    started = (await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC"}, headers=a.headers)).json()["data"]

    response = await platform.post(f"{BILLING}/confirm", json=_signed("pay_1", started["subscription_id"]), headers=b.headers)

    assert response.status_code == 400


async def test_a_forged_billing_webhook_is_refused(platform, razorpay_billing):
    body = b'{"event":"subscription.cancelled"}'
    response = await platform.post(
        "/api/v1/billing/razorpay/webhook", content=body,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": "bad"},
    )
    assert response.status_code == 401


async def test_operators_edit_prices_and_assign_plans(platform, session, make_merchant, make_brand):
    admin = await make_merchant("ops@cliq.example.com", platform_admin=True)
    brand = await make_brand(await make_merchant("vip@brands.example.com"), "VIP Brand", plan="TRIAL")
    plans = (await platform.get(f"{ADMIN}/plans", headers=admin.headers)).json()["data"]
    basic = next(p for p in plans if p["code"] == "BASIC")

    saved = await platform.put(
        f"{ADMIN}/plans/BASIC", json={**basic, "monthly_price": 549900}, headers=admin.headers
    )
    assigned = await platform.put(f"{ADMIN}/brands/{brand.id}/plan", json={"plan_code": "PRO"}, headers=admin.headers)
    owner_try = await platform.put(f"{ADMIN}/plans/BASIC", json=basic, headers=brand.owner.headers)

    assert saved.json()["data"]["monthly_price"] == 549900
    assert assigned.status_code == 200
    assert (await platform.get(BILLING, headers=brand.headers)).json()["data"]["plan"]["code"] == "PRO"
    assert owner_try.status_code == 403


async def test_the_launch_catalogue_limits_and_the_soft_order_limit(platform, make_merchant, make_brand):
    # Requirement 2026-12-08 (launch catalogue): products 50/500/5,000, orders a
    # month 100/1,000/unlimited (soft), messages 0/500/2,000.
    brand = await make_brand(await make_merchant("catalogue@brands.example.com"), "Catalogue Co", plan="BASIC")

    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]

    basic = data["plans"][0]
    pro = next(p for p in DEFAULT_PLANS if p["code"] == "PRO")
    # The plans document: products 50 / 500, photos 3 / 6, orders a month 100 / 1,000 (soft).
    assert [p["product_limit"] for p in (basic, pro)] == [50, 500]
    assert [p["photo_limit"] for p in (basic, pro)] == [3, 6]
    assert [p["monthly_order_limit"] for p in (basic, pro)] == [100, 1000]
    # Pro's messages and AI images are 0 until phone OTP and the AI studio work live (2026-12-12).
    assert [p["monthly_message_quota"] for p in (basic, pro)] == [0, 0]
    assert pro["monthly_ai_images"] == pro["monthly_ai_credits"] == 0
    orders = next(l for l in data["limits"] if l["key"] == "orders")
    assert orders == {"key": "orders", "label": "orders a month", "used": 0, "limit": 100, "soft": True}
    assert all(not l["soft"] for l in data["limits"] if l["key"] != "orders")
    assert data["order_limit"] is None


# ------------------------------------------------- stores in setup (hotfix 2026-12-17)


async def test_a_store_in_setup_stays_open_after_its_date_and_shows_no_trial(platform, session, make_merchant, make_brand):
    """Billed by hand with the setup fee paid: being built, not on a free trial, never paused automatically."""
    brand = await make_brand(await make_merchant("setup@brands.example.com"), "Setup Brand", plan="TRIAL")
    await _publish(platform, brand)
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))
    sub.setup_fee_paid_at = datetime.now(timezone.utc) - timedelta(days=3)
    await session.commit()
    await _expire_trial(session, brand)

    public = await platform.get(RESOLVE, headers=at(brand))
    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    setup = (await platform.get("/api/v1/brand/setup", headers=brand.headers)).json()["data"]

    assert public.status_code == 200
    assert data["in_setup"] is True and data["paused"] is False and data["subscription"]["lapsed"] is False
    assert data["trial_ends_at"] is None and data["trial_days_left"] is None
    assert "trial" not in json.dumps(setup).lower()


async def test_a_self_registered_store_without_a_setup_fee_keeps_the_trial(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("selfreg@brands.example.com"), "Selfreg Brand", plan="TRIAL")
    await _publish(platform, brand)

    before = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    await _expire_trial(session, brand)
    after = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    public = await platform.get(RESOLVE, headers=at(brand))

    assert before["in_setup"] is False and before["trial_days_left"] is not None
    assert after["in_setup"] is False and after["paused"] is True
    assert public.status_code == 404


async def test_a_store_built_by_the_team_pays_its_first_month_now_at_its_review(
    platform, session, make_merchant, make_brand, razorpay_billing
):
    """"Pay ₹699" at the review charges ₹699 now: no ₹5 card check with the month held to the trial's end.

    For a store already open to shoppers. One that isn't open yet pays once and its month waits
    for go-live: tests/brands/test_phase1_fixes.py.
    """
    from app.lifecycle import service as lifecycle
    from app.stores.models import Store

    brand = await make_brand(await make_merchant("built@brands.example.com"), "Built Brand", plan="TRIAL")
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))
    sub.billing_provider = "manual"
    sub.setup_fee_paid_at = datetime.now(timezone.utc)
    assert sub.current_period_end > datetime.now(timezone.utc)  # trial not over yet
    store = await session.scalar(select(Store).where(Store.tenant_id == brand.id))
    store.published, store.published_at = True, datetime.now(timezone.utc)
    await lifecycle.set_stage(session, brand.id, "REVIEW")
    await session.commit()

    started = (await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]
    create = next(c for c in razorpay_billing if c[1] == "/subscriptions")

    assert "start_at" not in create[2] and started["trial_days"] == 0
    assert started["setup_fee"] == 0 and started["first_charge"] == 69900
    confirmed = await platform.post(f"{BILLING}/confirm", json=_signed("pay_rv", started["subscription_id"]), headers=brand.headers)
    assert confirmed.json()["data"]["subscription"]["status"] == "ACTIVE"
