"""The client lifecycle (the plans document): setup fee, setup with a deadline
and free revisions, review link, first payment, live, team pause, the demo's
exemption, Razorpay by the team, salespeople's commission, and the Pro tools
(ads tracking, abandoned carts, product feed) that Basic never gets."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.lifecycle.models import ChangeRequest, StoreSetup, TeamNotification
from app.notifications.models import OutboxEmail
from app.subscriptions.models import BrandSubscription
from tests.brands.conftest import create_sellable_product

ADMIN = "/api/v1/platform/admin"
RESOLVE = "/api/v1/storefront/resolve"


def _host(brand) -> dict[str, str]:
    return {"Host": f"{brand.subdomain}.localhost"}


async def _ops(make_merchant):
    return await make_merchant("ops@lifecycle.example.com", platform_admin=True)


async def _pay(platform, admin, brand, *, amount, plan="BASIC", kind=None, ref="upi", paid_at=None, period="monthly"):
    body = {"amount": amount, "reference": ref, "paid_at": (paid_at or datetime.now(timezone.utc)).isoformat()}
    body |= {"plan_code": plan, "billing_period": period} | ({"kind": kind} if kind else {})
    response = await platform.post(f"{ADMIN}/brands/{brand.id}/payments", json=body, headers=admin.headers)
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def _publish(platform, brand) -> None:
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)


# --------------------------------------------------------------- stages


async def test_a_basic_client_moves_from_registered_to_live(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("journey@lifecycle.example.com"), "Journey", plan="TRIAL")

    registered = (await platform.get("/api/v1/brand/lifecycle", headers=brand.headers)).json()["data"]
    await _pay(platform, admin, brand, amount=50000, kind="setup_fee", ref="UPI-SETUP")
    in_setup = (await platform.get("/api/v1/brand/lifecycle", headers=brand.headers)).json()["data"]
    review = await platform.put(f"{ADMIN}/clients/{brand.id}/setup", json={"stage": "REVIEW"}, headers=admin.headers)
    await _pay(platform, admin, brand, amount=69900, ref="UPI-M1")
    paid = (await platform.get("/api/v1/brand/lifecycle", headers=brand.headers)).json()["data"]
    live = await platform.put(f"{ADMIN}/clients/{brand.id}/setup", json={"stage": "LIVE"}, headers=admin.headers)

    assert registered["stage"] == "REGISTERED"
    assert in_setup["stage"] == "IN_SETUP" and in_setup["free_revisions"] == 1
    started = datetime.fromisoformat(in_setup["setup_started_at"])
    assert in_setup["setup_deadline"] == str((started + timedelta(hours=5, minutes=30)).date() + timedelta(days=7))
    assert review.status_code == 200 and review.json()["data"]["setup"]["stage"] == "REVIEW"
    # The team sees who to contact without asking.
    assert review.json()["data"]["owner_email"] == "journey@lifecycle.example.com"
    # Paid by hand before go-live: received, but the month waits for the store to go live.
    assert paid["stage"] == "REVIEW" and paid["first_paid_at"] is None
    assert live.json()["data"]["setup"]["stage"] == "LIVE" and live.json()["data"]["setup"]["live_at"]
    assert live.json()["data"]["setup"]["first_paid_at"]
    # The private review link is offered while the store isn't public.
    assert in_setup["preview_url"] and "preview=" in in_setup["preview_url"]


async def test_free_revisions_then_charged_change_requests_reach_the_team(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("changes@lifecycle.example.com"), "Changes", plan="TRIAL")
    await _pay(platform, admin, brand, amount=50000, kind="setup_fee", ref="UPI-SETUP-C")

    first = await platform.post("/api/v1/brand/change-requests", json={"description": "Make the banner green"}, headers=brand.headers)
    second = await platform.post("/api/v1/brand/change-requests", json={"description": "Move the logo left"}, headers=brand.headers)
    quoted = await platform.put(f"{ADMIN}/change-requests/{second.json()['data']['id']}", json={"quote_amount": 50000}, headers=admin.headers)
    inbox = (await platform.get(f"{ADMIN}/notifications", headers=admin.headers)).json()["data"]

    assert first.json()["data"]["charged"] is False and second.json()["data"]["charged"] is True
    assert quoted.json()["data"]["quote_amount"] == 50000
    setup = await session.scalar(select(StoreSetup).where(StoreSetup.tenant_id == brand.id))
    assert (setup.revisions_used, setup.free_revisions) == (1, 1)
    mine = [n for n in inbox if n["tenant_id"] == str(brand.id) and n["kind"] == "change_request"]
    assert len(mine) == 2 and any("charged" in n["title"] for n in mine)
    # The merchant can't touch the team's side.
    assert (await platform.get(f"{ADMIN}/notifications", headers=brand.owner.headers)).status_code == 403


async def test_a_pro_store_gets_ten_days_and_two_revisions(platform, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("pro-setup@lifecycle.example.com"), "Pro Setup", plan="TRIAL")
    await platform.put(f"{ADMIN}/brands/{brand.id}/plan", json={"plan_code": "PRO", "billing_period": "monthly"}, headers=admin.headers)
    await _pay(platform, admin, brand, amount=150000, kind="setup_fee", ref="UPI-PRO-SETUP")

    data = (await platform.get("/api/v1/brand/lifecycle", headers=brand.headers)).json()["data"]

    started = datetime.fromisoformat(data["setup_started_at"])
    assert data["free_revisions"] == 2
    assert data["setup_deadline"] == str((started + timedelta(hours=5, minutes=30)).date() + timedelta(days=10))


# ----------------------------------------------------------- pause / exempt


async def test_the_team_pauses_and_unpauses_a_store(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("pause@lifecycle.example.com"), "Pause Me", plan="BASIC")
    await _publish(platform, brand)

    paused = await platform.post(f"{ADMIN}/clients/{brand.id}/pause", json={"reason": "December not paid"}, headers=admin.headers)
    closed = await platform.get(RESOLVE, headers=_host(brand))
    billing = await platform.get("/api/v1/brand/billing", headers=brand.headers)
    products = await platform.get("/api/v1/catalogue/products", headers=brand.headers)
    await platform.post(f"{ADMIN}/clients/{brand.id}/unpause", headers=admin.headers)
    reopened = await platform.get(RESOLVE, headers=_host(brand))

    assert paused.status_code == 200 and paused.json()["data"]["paused_by_team"] is True
    assert closed.status_code == 404 and closed.json()["error"]["code"] == "STORE_PAUSED"
    # The dashboard keeps working and shows how to pay.
    assert billing.status_code == 200 and billing.json()["data"]["paused"] is True
    assert billing.json()["data"]["paused_by_team"] is True
    assert products.status_code == 200
    assert reopened.status_code == 200


async def test_the_demo_is_exempt_never_paused_and_unlimited(platform, session, make_merchant, make_brand):
    from app.subscriptions.constants import Limit
    from app.subscriptions.entitlements import get_entitlements

    admin = await _ops(make_merchant)
    demo = await make_brand(await make_merchant("demo@lifecycle.example.com"), "Demo Store", plan="BASIC")
    saved = await platform.put(f"{ADMIN}/clients/{demo.id}/overrides", json={"billing_exempt": True, "feature_overrides": {}}, headers=admin.headers)
    await session.execute(update(BrandSubscription).where(BrandSubscription.tenant_id == demo.id).values(
        current_period_start=datetime.now(timezone.utc) - timedelta(days=120),
        current_period_end=datetime.now(timezone.utc) - timedelta(days=90)))  # fmt: skip
    await session.commit()
    await _publish(platform, demo)

    refused = await platform.post(f"{ADMIN}/clients/{demo.id}/pause", json={"reason": "test"}, headers=admin.headers)
    ent = await get_entitlements(session, demo.id)

    assert saved.json()["data"]["billing_exempt"] is True
    assert refused.status_code == 400
    assert (await platform.get(RESOLVE, headers=_host(demo))).status_code == 200
    assert ent.limit(Limit.PRODUCTS) is None and ent.limit(Limit.ORDERS) is None and ent.limit(Limit.PHOTOS) is None


async def test_overrides_refuse_features_not_offered(platform, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("refuse@lifecycle.example.com"), "Refuse", plan="BASIC")

    for feature in ("first_month_refund", "shiprocket", "ai_studio", "phone_otp"):
        response = await platform.put(
            f"{ADMIN}/clients/{brand.id}/overrides", json={"billing_exempt": False, "feature_overrides": {feature: True}}, headers=admin.headers
        )
        assert response.status_code == 422, feature


async def test_a_hand_billed_store_is_never_paused_by_itself_and_the_team_hears(platform, session, make_merchant, make_brand):
    from app.lifecycle.service import missed_payment_notices
    from app.subscriptions.service import lapsed

    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("missed@lifecycle.example.com"), "Missed", plan="TRIAL")
    await _pay(platform, admin, brand, amount=69900 + 50000, ref="UPI-FIRST", paid_at=datetime.now(timezone.utc) - timedelta(days=40))
    await _publish(platform, brand)

    sent = await missed_payment_notices(session)
    again = await missed_payment_notices(session)
    await session.commit()
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))

    assert sub.current_period_end < datetime.now(timezone.utc) and lapsed(sub) is False
    assert (await platform.get(RESOLVE, headers=_host(brand))).status_code == 200
    assert sent == 1 and again == 0
    note = await session.scalar(select(TeamNotification).where(TeamNotification.tenant_id == brand.id, TeamNotification.kind == "missed_payment"))
    assert note is not None and note.status == "OPEN"


# --------------------------------------------------------------- Razorpay


async def test_merchants_ask_for_razorpay_help_and_the_team_enters_keys(platform, session, make_merchant, make_brand, monkeypatch):
    from app.core.config import get_settings
    from app.payments import gateway

    monkeypatch.setattr(get_settings(), "merchant_razorpay_keys", False)

    async def keys_ok(key_id, key_secret):
        return None

    monkeypatch.setattr(gateway, "check_keys", keys_ok)
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("rzp@lifecycle.example.com"), "Razor", plan="BASIC")
    keys = {"key_id": "rzp_test_abcdefgh", "key_secret": "secret-123456", "is_enabled": True}

    merchant_try = await platform.put("/api/v1/admin/payment-gateway", json=keys, headers=brand.headers)
    shown = (await platform.get("/api/v1/admin/payment-gateway", headers=brand.headers)).json()["data"]
    helped = await platform.post("/api/v1/brand/help/razorpay", json={"note": "Please call me"}, headers=brand.headers)
    team = await platform.put(f"{ADMIN}/clients/{brand.id}/razorpay", json=keys, headers=admin.headers)
    after = (await platform.get("/api/v1/admin/payment-gateway", headers=brand.headers)).json()["data"]
    disconnect = await platform.delete("/api/v1/admin/payment-gateway", headers=brand.headers)
    oauth = await platform.post("/api/v1/admin/payment-gateway/oauth/start", headers=brand.headers)
    client = (await platform.get(f"{ADMIN}/clients/{brand.id}", headers=admin.headers)).json()["data"]

    assert merchant_try.status_code == 403 and merchant_try.json()["error"]["code"] == "FEATURE_DISABLED"
    assert shown["merchant_keys"] is False and shown["oauth"] is False
    assert helped.status_code == 201
    note = await session.scalar(select(TeamNotification).where(TeamNotification.tenant_id == brand.id, TeamNotification.kind == "razorpay_help"))
    assert note is not None and "Please call me" in (note.body or "")
    assert team.status_code == 200, team.text
    assert after["connected"] is True and after["key_id"] == "rzp_test_abcdefgh"
    assert disconnect.status_code == 403  # the team manages it
    assert oauth.status_code == 403 and oauth.json()["error"]["code"] == "FEATURE_DISABLED"
    assert client["razorpay_connected"] is True


# ------------------------------------------------------------ commissions


async def test_salespeople_earn_a_fixed_amount_per_payment_for_twelve_months(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    a = await make_brand(await make_merchant("client-a@lifecycle.example.com"), "Client A", plan="TRIAL")
    b = await make_brand(await make_merchant("client-b@lifecycle.example.com"), "Client B", plan="TRIAL")
    c = await make_brand(await make_merchant("client-c@lifecycle.example.com"), "Client C", plan="TRIAL")
    person = (await platform.post(f"{ADMIN}/salespeople", json={"name": "Anu"}, headers=admin.headers)).json()["data"]
    await platform.put(f"{ADMIN}/clients/{a.id}/setup", json={"salesperson_id": person["id"]}, headers=admin.headers)
    await platform.put(f"{ADMIN}/clients/{b.id}/setup", json={"salesperson_id": person["id"], "commission_amount": 20000}, headers=admin.headers)
    # Client C has no salesperson: no commission.
    month = datetime(2027, 3, 10, 6, 0, tzinfo=timezone.utc)
    await _pay(platform, admin, a, amount=50000, kind="setup_fee", ref="A-SETUP", paid_at=month - timedelta(days=1))
    await _pay(platform, admin, a, amount=69900, ref="A-M1", paid_at=month)
    await _pay(platform, admin, b, amount=69900 + 50000, ref="B-M1", paid_at=datetime(2026, 3, 5, tzinfo=timezone.utc))
    await _pay(platform, admin, b, amount=69900, ref="B-M13", paid_at=month)  # 12 months later: none
    await _pay(platform, admin, c, amount=69900 + 50000, ref="C-M1", paid_at=month)
    settings = await platform.put(f"{ADMIN}/settings", json={"trial_days": 7, "plan_tax_percent": "0", "default_commission": 15000}, headers=admin.headers)

    report = (await platform.get(f"{ADMIN}/commissions?month=2027-03", headers=admin.headers)).json()["data"]

    assert settings.json()["data"]["default_commission"] == 15000
    assert [(line["client"], line["commission"]) for line in report["lines"]] == [("Client A", 15000), ("Client A", 15000)]
    assert report["total"] == 30000
    assert report["totals"] == [{"salesperson_id": person["id"], "salesperson": "Anu", "payments": 2, "total": 30000}]
    early = (await platform.get(f"{ADMIN}/commissions?month=2026-03", headers=admin.headers)).json()["data"]
    assert [(line["client"], line["commission"]) for line in early["lines"]] == [("Client B", 20000)]


# ---------------------------------------------------------- Pro tools


async def test_ads_tracking_is_pro_only_and_reaches_only_a_pro_storefront(platform, make_merchant, make_brand):
    basic = await make_brand(await make_merchant("ads-basic@lifecycle.example.com"), "Ads Basic", plan="BASIC")
    pro = await make_brand(await make_merchant("ads-pro@lifecycle.example.com"), "Ads Pro", plan="PRO")
    for brand in (basic, pro):
        await _publish(platform, brand)
    ids = {"meta_pixel_id": "123456789012345", "ga_measurement_id": "G-ABC123XYZ"}

    refused = await platform.put("/api/v1/brand/ads-tracking", json=ids, headers=basic.headers)
    saved = await platform.put("/api/v1/brand/ads-tracking", json=ids, headers=pro.headers)
    bad = await platform.put("/api/v1/brand/ads-tracking", json={"meta_pixel_id": "<script>"}, headers=pro.headers)
    pro_store = (await platform.get(RESOLVE, headers=_host(pro))).json()["data"]["features"]
    basic_store = (await platform.get(RESOLVE, headers=_host(basic))).json()["data"]["features"]

    assert refused.status_code == 403 and refused.json()["error"]["code"] == "FEATURE_NOT_IN_PLAN"
    assert refused.json()["error"]["details"][0]["upgrade_plan"] == "PRO"
    assert saved.status_code == 200 and bad.status_code == 422
    assert pro_store["ads"] == ids
    assert basic_store["ads"] is None
    assert basic_store["powered_by_footer"] is True and pro_store["powered_by_footer"] is False
    assert basic_store["photo_limit"] == 3 and pro_store["photo_limit"] == 6
    assert basic_store["coupons"] is False and pro_store["coupons"] is True


async def test_protected_stores_keep_their_storefront_switches_off(platform, session, make_merchant, make_brand):
    # Slyd and Camaleon get these overrides in the migration, so nothing new appears on them.
    brand = await make_brand(await make_merchant("kept@lifecycle.example.com"), "Kept", plan="BASIC")
    await session.execute(update(BrandSubscription).where(BrandSubscription.tenant_id == brand.id).values(
        feature_overrides={"whatsapp_order_button": False, "powered_by_footer": False}))  # fmt: skip
    await session.commit()
    await _publish(platform, brand)

    features = (await platform.get(RESOLVE, headers=_host(brand))).json()["data"]["features"]

    assert features["whatsapp_order_button"] is False and features["powered_by_footer"] is False and features["ads"] is None


async def test_the_abandoned_cart_list_has_a_whatsapp_link_on_pro_only(platform, session, make_merchant, make_brand):
    from app.cart.models import Cart

    pro = await make_brand(await make_merchant("carts-pro@lifecycle.example.com"), "Carts Pro", plan="PRO")
    basic = await make_brand(await make_merchant("carts-basic@lifecycle.example.com"), "Carts Basic", plan="BASIC")
    await _publish(platform, pro)
    product = await create_sellable_product(platform, pro, "Linen Kurta")
    cart = (await platform.post("/api/v1/cart/guest", headers=_host(pro))).json()["data"]
    shopper = {**_host(pro), "X-Cart-Token": cart["guest_token"]}
    await platform.post("/api/v1/cart/items", json={"variant_id": product["variant_id"], "quantity": 2}, headers=shopper)
    saved = await platform.put("/api/v1/storefront/cart/contact", json={"name": "Asha K", "phone": "98765 43210"}, headers=shopper)
    await session.execute(update(Cart).where(Cart.id == uuid.UUID(cart["id"])).values(last_activity_at=datetime.now(timezone.utc) - timedelta(hours=3)))
    await session.commit()

    listed = (await platform.get("/api/v1/admin/abandoned-carts", headers=pro.headers)).json()["data"]
    refused = await platform.get("/api/v1/admin/abandoned-carts", headers=basic.headers)

    assert saved.json()["data"]["saved"] is True
    assert len(listed) == 1
    row = listed[0]
    assert (row["name"], row["phone"], row["item_count"]) == ("Asha K", "98765 43210", 2)
    assert row["whatsapp_url"].startswith("https://wa.me/919876543210?text=Hi%20Asha")
    assert refused.status_code == 403


async def test_the_product_feed_needs_pro_and_a_verified_domain(platform, session, make_merchant, make_brand):
    from app.tenants.models import TenantDomain

    pro = await make_brand(await make_merchant("feed@lifecycle.example.com"), "Feed Pro", plan="PRO")
    await _publish(platform, pro)
    await create_sellable_product(platform, pro, "Silk Saree", price="2499.00")
    before = (await platform.get("/api/v1/brand/product-feed", headers=pro.headers)).json()["data"]
    no_feed = await platform.get("/api/v1/storefront/product-feed.xml", headers=_host(pro))
    session.add(TenantDomain(tenant_id=pro.id, domain="shop.feed.example", is_primary=True, verified_at=datetime.now(timezone.utc)))
    await session.commit()

    after = (await platform.get("/api/v1/brand/product-feed", headers=pro.headers)).json()["data"]
    feed = await platform.get("/api/v1/storefront/product-feed.xml", headers={"Host": "shop.feed.example"})

    assert before["ready"] is False and no_feed.status_code == 404
    assert after["ready"] is True and after["feed_url"] == "https://shop.feed.example/api/v1/storefront/product-feed.xml"
    assert feed.status_code == 200 and feed.headers["content-type"].startswith("application/xml")
    assert "<g:price>2499.00 INR</g:price>" in feed.text and "https://shop.feed.example/products/" in feed.text


async def test_basic_refuses_a_fourth_photo_and_pro_a_seventh(platform, make_merchant, make_brand):
    basic = await make_brand(await make_merchant("photos-basic@lifecycle.example.com"), "Photos Basic", plan="BASIC")
    category = (await platform.post("/api/v1/catalogue/categories", json={"name": "Shirts"}, headers=basic.headers)).json()["data"]
    images = [{"url": f"https://cdn.example.com/{i}.jpg", "is_primary": i == 0} for i in range(4)]

    four = await platform.post(
        "/api/v1/catalogue/products", json={"category_id": category["id"], "name": "Four photos", "images": images}, headers=basic.headers
    )
    three = await platform.post(
        "/api/v1/catalogue/products", json={"category_id": category["id"], "name": "Three photos", "images": images[:3]}, headers=basic.headers
    )

    assert four.status_code == 403 and four.json()["error"]["details"][0]["limit"] == "photos"
    assert four.json()["error"]["details"][0]["upgrade_plan"] == "PRO"
    assert three.status_code == 201


async def test_a_private_review_link_opens_an_unpublished_store(platform, make_merchant, make_brand):
    from app.lifecycle.preview import make_token

    brand = await make_brand(await make_merchant("review@lifecycle.example.com"), "Review Me", plan="TRIAL")
    other = await make_brand(await make_merchant("other@lifecycle.example.com"), "Other", plan="TRIAL")

    public = await platform.get(RESOLVE, headers=_host(brand))
    with_link = await platform.get(RESOLVE, headers={**_host(brand), "X-Store-Preview": make_token(brand.id)})
    wrong = await platform.get(RESOLVE, headers={**_host(brand), "X-Store-Preview": make_token(other.id)})
    expired = await platform.get(RESOLVE, headers={**_host(brand), "X-Store-Preview": make_token(brand.id, days=-1)})

    assert public.status_code == 404
    assert with_link.status_code == 200 and with_link.json()["data"]["preview"] is True
    assert wrong.status_code == 404 and expired.status_code == 404


@pytest.mark.parametrize("plan", ["BASIC", "PRO"])
async def test_a_domain_request_is_pro_only(plan, platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant(f"domain-{plan.lower()}@lifecycle.example.com"), f"Domain {plan}", plan=plan)

    response = await platform.post("/api/v1/brand/domain-request", json={"domain": "https://MyShop.in/"}, headers=brand.headers)

    if plan == "BASIC":
        assert response.status_code == 403
    else:
        assert response.status_code == 201 and response.json()["data"]["domain"] == "myshop.in"
        note = await session.scalar(select(TeamNotification).where(TeamNotification.tenant_id == brand.id))
        assert note.kind == "domain_request"


async def test_change_requests_stay_with_their_store(platform, session, make_merchant, make_brand):
    a = await make_brand(await make_merchant("iso-a@lifecycle.example.com"), "Iso A", plan="TRIAL")
    b = await make_brand(await make_merchant("iso-b@lifecycle.example.com"), "Iso B", plan="TRIAL")
    await platform.post("/api/v1/brand/change-requests", json={"description": "Only for A"}, headers=a.headers)

    seen_by_b = (await platform.get("/api/v1/brand/lifecycle", headers=b.headers)).json()["data"]["change_requests"]

    assert seen_by_b == []
    assert len((await session.scalars(select(ChangeRequest).where(ChangeRequest.tenant_id == a.id))).all()) == 1


async def test_a_salesperson_gets_a_login_and_sees_only_their_own_clients_and_commission(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    mine = await make_brand(await make_merchant("sales-mine@lifecycle.example.com"), "Mine Co", plan="TRIAL")
    other = await make_brand(await make_merchant("sales-other@lifecycle.example.com"), "Other Co", plan="TRIAL")
    anu = (await platform.post(f"{ADMIN}/salespeople", json={"name": "Anu", "email": " Anu@Sales.example.com "}, headers=admin.headers)).json()["data"]
    ravi = (await platform.post(f"{ADMIN}/salespeople", json={"name": "Ravi"}, headers=admin.headers)).json()["data"]
    clash = await platform.post(f"{ADMIN}/salespeople", json={"name": "Copy", "email": "anu@sales.example.com"}, headers=admin.headers)
    await platform.put(f"{ADMIN}/clients/{mine.id}/setup", json={"salesperson_id": anu["id"]}, headers=admin.headers)
    await platform.put(f"{ADMIN}/clients/{other.id}/setup", json={"salesperson_id": ravi["id"]}, headers=admin.headers)
    now = datetime.now(timezone.utc)
    await _pay(platform, admin, mine, amount=69900, ref="MINE-1", paid_at=now)
    await _pay(platform, admin, other, amount=69900, ref="OTHER-1", paid_at=now)

    no_email = await platform.post(f"{ADMIN}/salespeople/{ravi['id']}/login", headers=admin.headers)
    sent = await platform.post(f"{ADMIN}/salespeople/{anu['id']}/login", headers=admin.headers)
    outsider = await make_merchant("not-ops@sales.example.com")
    refused = await platform.post(f"{ADMIN}/salespeople/{anu['id']}/login", headers=outsider.headers)

    assert anu["email"] == "anu@sales.example.com" and anu["has_login"] is False
    assert clash.status_code == 409
    assert no_email.status_code == 400
    assert refused.status_code in (401, 403)
    assert sent.status_code == 200, sent.text
    link = sent.json()["data"]["set_password_link"]
    mail = await session.scalar(select(OutboxEmail).where(OutboxEmail.kind == "salesperson-invite"))
    assert mail is not None and mail.to_address == "anu@sales.example.com" and "/sales" in mail.text_body
    listed = {p["name"]: p for p in (await platform.get(f"{ADMIN}/salespeople", headers=admin.headers)).json()["data"]}
    assert listed["Anu"]["has_login"] is True and listed["Ravi"]["has_login"] is False

    # Anu chooses a password from the link and signs in to see their own clients only.
    token = link.split("token=")[1]
    from urllib.parse import unquote

    reset = await platform.post("/api/v1/platform/auth/password/reset", json={"token": unquote(token), "password": "Sales-Pass-2027"})
    assert reset.status_code == 200, reset.text
    login = await platform.post("/api/v1/platform/auth/login", json={"email": "anu@sales.example.com", "password": "Sales-Pass-2027"})
    headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
    me = (await platform.get("/api/v1/sales/me", headers=headers)).json()["data"]
    assert [c["name"] for c in me["clients"]] == ["Mine Co"]
    assert me["total_this_month"] == 15000 and [line["client"] for line in me["this_month"]] == ["Mine Co"]
    assert me["clients"][0]["commission_until"] is not None
    # A store owner who is not a salesperson gets nothing; the team sees the same as Anu.
    assert (await platform.get("/api/v1/sales/me", headers=outsider.headers)).status_code == 404
    team_view = (await platform.get(f"{ADMIN}/salespeople/{anu['id']}", headers=admin.headers)).json()["data"]
    assert team_view["total_this_month"] == 15000

    # Turned off: the dashboard closes.
    await platform.put(f"{ADMIN}/salespeople/{anu['id']}", json={"name": "Anu", "email": "anu@sales.example.com", "is_active": False}, headers=admin.headers)
    assert (await platform.get("/api/v1/sales/me", headers=headers)).status_code == 404


async def test_the_team_gives_one_store_more_products_and_no_other_store_changes(platform, session, make_merchant, make_brand):
    from app.subscriptions.constants import Limit
    from app.subscriptions.entitlements import get_entitlements

    admin = await _ops(make_merchant)
    cam = await make_brand(await make_merchant("cam@lifecycle.example.com"), "Cam", plan="BASIC")
    other = await make_brand(await make_merchant("other@lifecycle.example.com"), "Other", plan="BASIC")
    plan_cap = (await get_entitlements(session, other.id)).limit(Limit.PRODUCTS)

    saved = await platform.put(
        f"{ADMIN}/clients/{cam.id}/overrides",
        json={"billing_exempt": False, "feature_overrides": {"coupons": True}, "limit_overrides": {"products": 100}},
        headers=admin.headers,
    )
    # Saving switches without limit_overrides leaves the limit alone.
    kept = await platform.put(
        f"{ADMIN}/clients/{cam.id}/overrides", json={"billing_exempt": False, "feature_overrides": {"coupons": True}}, headers=admin.headers
    )
    bad = await platform.put(
        f"{ADMIN}/clients/{cam.id}/overrides",
        json={"billing_exempt": False, "feature_overrides": {}, "limit_overrides": {"orders": 5}},
        headers=admin.headers,
    )
    session.expire_all()

    assert saved.status_code == 200 and saved.json()["data"]["limit_overrides"] == {"products": 100}
    assert kept.json()["data"]["limit_overrides"] == {"products": 100}
    assert bad.status_code == 422
    assert (await get_entitlements(session, cam.id)).limit(Limit.PRODUCTS) == 100
    assert (await get_entitlements(session, other.id)).limit(Limit.PRODUCTS) == plan_cap != 100
