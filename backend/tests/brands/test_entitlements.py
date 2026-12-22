"""Plan × gated feature × endpoint: allowed plans get 2xx, the others FEATURE_NOT_IN_PLAN.

Every call goes straight to the API with the brand's own token, the way a
script (not the console) would: the server is the only gate.
"""

from __future__ import annotations

import pytest

from app.lifecycle.service import went_live
from app.subscriptions.constants import (
    ALL_FEATURES,
    BASIC_FEATURES,
    CUSTOM_ALLOWED_FEATURES,
    EXTRA_FEATURES,
    NEVER_FEATURES,
    NOT_INCLUDED_FEATURES,
    PRO_FEATURES,
    Feature,
    SubscriptionStatus,
)
from app.subscriptions.models import CustomPlanTerms
from app.subscriptions.service import SubscriptionService
from tests.brands.conftest import open_store

PERIOD = "start_date=2026-11-01&end_date=2026-11-30"

# feature -> every endpoint that exposes it: (method, path, json body)
ENDPOINTS: dict[Feature, list[tuple[str, str, dict | None]]] = {
    Feature.SHIPROCKET: [
        ("GET", "/api/v1/admin/shipping/provider", None),
        ("GET", "/api/v1/admin/shipping/provider/account", None),
    ],
    Feature.EMAIL_CAMPAIGNS: [
        ("GET", "/api/v1/admin/marketing/summary", None),
        ("GET", "/api/v1/admin/marketing/campaigns", None),
    ],
    Feature.AI_STUDIO: [
        ("GET", "/api/v1/admin/ai/credits", None),
        ("GET", "/api/v1/admin/ai/jobs", None),
    ],
    Feature.AUDIT_LOG: [("GET", "/api/v1/admin/audit-logs", None)],
    Feature.GST_COD_REPORTS: [
        ("GET", f"/api/v1/admin/gst/report?{PERIOD}", None),
        ("GET", f"/api/v1/admin/cod/report?{PERIOD}", None),
    ],
    Feature.CUSTOMER_TAGS: [("GET", "/api/v1/admin/customers/tags", None)],
    Feature.SHEETS_EXPORT: [("GET", "/api/v1/admin/integrations/google-sheets", None)],
    Feature.TEAM_ROLES: [
        ("POST", "/api/v1/admin/staff",
         {"name": "Packer", "email": "packer@brand.example.com", "phone": "+919811100001", "password": "Packer-pass-123"}),
    ],
    Feature.PHONE_OTP: [("POST", "/api/v1/auth/widget/login", {"access_token": "__msg91__"})],
    # Basic takes guest orders only: no shopper sign-up or sign-in at all.
    Feature.CUSTOMER_ACCOUNTS: [
        ("POST", "/api/v1/auth/email/signup", {"email": "shopper@entitlements.example.com", "password": "Shopper-pass-123"}),
    ],
    # The body's domain is made unique per brand in the test.
    Feature.CUSTOM_DOMAINS: [("POST", "/api/v1/brand/domains", {"domain": "__brand__"})],
    Feature.THEME_TEMPLATES_ALL: [("PUT", "/api/v1/brand/store", {"theme": "pulse"})],
    Feature.LOOKBOOKS: [("POST", "/api/v1/admin/looks", {"title": "Spring edit"})],
    Feature.COUPONS: [("GET", "/api/v1/admin/coupons", None)],
}  # fmt: skip

# Every gated feature has at least one endpoint in the matrix, except those
# that only drive background jobs, the storefront or the console (tested in
# their own files), and the multipart bulk upload (test_plan_limits.py).
JOB_ONLY = {Feature.ABANDONED_CART_EMAILS, Feature.REVIEW_REQUEST_EMAILS, Feature.ORDER_EMAILS}  # orders: tests/orders/test_order_emails.py
NO_ENDPOINT = {
    Feature.THEME_EDITOR, Feature.THEME_ADVANCED_SECTIONS, Feature.THEME_CUSTOM_CSS, Feature.PRIORITY_SUPPORT,
    Feature.AI_CHAT, Feature.FIRST_MONTH_REFUND, Feature.WHATSAPP_ORDER_BUTTON, Feature.POWERED_BY_FOOTER,
    Feature.BULK_UPLOAD, Feature.ADS_TRACKING, Feature.ABANDONED_CART_LIST, Feature.PRODUCT_FEED,
    Feature.WHATSAPP_ORDER_REQUESTS,  # tests/orders/test_whatsapp_orders.py
}  # fmt: skip


def test_every_gated_feature_is_in_the_matrix():
    assert set(Feature) - JOB_ONLY - NO_ENDPOINT == set(ENDPOINTS)


def test_each_plan_has_its_features():
    """The plans of "Ecommee plans and how it works"."""
    from app.subscriptions.constants import DEFAULT_PLANS

    on = {p["code"]: {k for k, v in p["features"].items() if v} for p in DEFAULT_PLANS}
    assert on["BASIC"] == {"whatsapp_order_button", "powered_by_footer", "priority_support", "audit_log", "bulk_upload"}
    assert on["PRO"] == {
        "whatsapp_order_button", "priority_support", "audit_log", "ads_tracking", "abandoned_cart_list",
        "product_feed", "coupons", "customer_accounts", "bulk_upload", "custom_domains", "theme_templates_all",
        "team_roles", "order_emails",
    }  # fmt: skip
    assert on["CUSTOM"] == on["PRO"]  # a Custom quote starts as Pro; extras are switched on per client
    # Extras, "not included right now" and never-offered features are on no listed plan.
    for code in ("BASIC", "PRO", "CUSTOM"):
        assert not on[code] & {f.value for f in EXTRA_FEATURES | NOT_INCLUDED_FEATURES | NEVER_FEATURES}
    assert "GROWTH" not in {p["code"] for p in DEFAULT_PLANS if p["is_active"]}


def test_the_plan_numbers_match_the_document():
    from app.subscriptions.constants import DEFAULT_PLANS, PLAN_FREE_REVISIONS, PLAN_SETUP_DAYS

    plans = {p["code"]: p for p in DEFAULT_PLANS}
    keys = ("monthly_price", "yearly_price", "setup_fee", "product_limit", "photo_limit", "monthly_order_limit", "staff_limit")
    assert {k: plans["BASIC"][k] for k in keys} == dict(zip(keys, (69900, 769900, 50000, 100, 3, 100, 1)))
    assert {k: plans["PRO"][k] for k in keys} == dict(zip(keys, (149900, 1649900, 50000, 1000, 6, 1000, 2)))
    assert (plans["CUSTOM"]["monthly_price"], plans["CUSTOM"]["setup_fee"]) == (199900, 999900)  # "from" prices
    assert PLAN_SETUP_DAYS["BASIC"] == 7 and PLAN_SETUP_DAYS["PRO"] == 7
    assert PLAN_FREE_REVISIONS == {"BASIC": 1, "PRO": 2, "CUSTOM": 2}


def test_lookbooks_are_an_extra_for_custom_clients_only():
    from app.subscriptions.constants import DEFAULT_PLANS

    plans = {p["code"]: p for p in DEFAULT_PLANS}
    assert not any(plans[c]["features"][Feature.LOOKBOOKS.value] for c in ("BASIC", "PRO", "CUSTOM"))
    assert Feature.LOOKBOOKS in EXTRA_FEATURES and Feature.LOOKBOOKS in CUSTOM_ALLOWED_FEATURES


MATRIX = set(ENDPOINTS)
PLANS = {
    # plan setup -> features it must allow
    "TRIAL": MATRIX & BASIC_FEATURES,
    "BASIC": MATRIX & BASIC_FEATURES,
    "PRO": MATRIX & PRO_FEATURES,
    # A Custom quote with every feature ticked still gets nothing not included right now.
    # Terms written straight to the database (the terms API refuses features not
    # offered right now; tests switch the platform flags on, so they pass here).
    "CUSTOM_ALL": MATRIX - NEVER_FEATURES,
    "CUSTOM_LOOKBOOKS_ONLY": {Feature.LOOKBOOKS},
}

CASES = [
    pytest.param(plan, feature, i, id=f"{plan}-{feature.value}-{i}")
    for plan in PLANS
    for feature, endpoints in ENDPOINTS.items()
    for i in range(len(endpoints))
]


async def _brand_on(plan: str, platform, session, make_merchant, make_brand):
    owner = await make_merchant(f"{plan.lower()}@entitlements.example.com")
    if plan == "TRIAL":
        return await make_brand(owner, f"{plan} Brand", plan="TRIAL")
    if plan.startswith("CUSTOM"):
        brand = await make_brand(owner, f"{plan} Brand", plan="CUSTOM")
        features = ALL_FEATURES if plan == "CUSTOM_ALL" else {f: f == Feature.LOOKBOOKS.value for f in ALL_FEATURES}
        session.add(CustomPlanTerms(
            tenant_id=brand.id, monthly_price=900000, yearly_price=9000000, setup_fee=0, product_limit=None,
            staff_limit=5, published_look_limit=None, monthly_message_quota=100, monthly_ai_images=10, features=features,
        ))  # fmt: skip
        await session.commit()
        return brand
    return await make_brand(owner, f"{plan} Brand", plan=plan)


@pytest.mark.parametrize(("plan", "feature", "index"), CASES)
async def test_entitlement_matrix(plan, feature, index, platform, session, make_merchant, make_brand, msg91):
    brand = await _brand_on(plan, platform, session, make_merchant, make_brand)
    method, path, body = ENDPOINTS[feature][index]
    headers = dict(brand.headers)
    if feature in (Feature.PHONE_OTP, Feature.CUSTOMER_ACCOUNTS):
        # Shoppers sign in on the store's own host, without a brand token.
        await open_store(session, brand)
        if plan == "TRIAL":  # shoppers can't reach an unpaid store unless the team opened it
            await went_live(session, brand.id)
            await session.commit()
        headers = {"Host": f"{brand.subdomain}.localhost"}
    if feature is Feature.PHONE_OTP:
        body = {"access_token": msg91.token_for("+919811122233")}
    if feature is Feature.CUSTOM_DOMAINS:
        body = {"domain": f"shop.{brand.subdomain}.example"}

    response = await platform.request(method, path, json=body, headers=headers)

    if feature in PLANS[plan]:
        assert 200 <= response.status_code < 300, (plan, path, response.status_code, response.text)
    else:
        assert response.status_code == 403, (plan, path, response.text)
        error = response.json()["error"]
        assert error["code"] == "FEATURE_NOT_IN_PLAN"
        detail = error["details"][0]
        assert detail["reason"] == "feature_not_in_plan" and detail["feature"] == feature.value
        # The cheapest plan that unlocks it, for an "Available on Pro" card: Pro for Pro's
        # tools (even while Pro is not on sale), none for extras and features not included.
        expected = "BASIC" if feature in BASIC_FEATURES else "PRO" if feature in PRO_FEATURES else None
        assert detail["upgrade_plan"] == expected, (plan, feature)


async def test_an_anonymous_caller_gets_no_plan_hint(platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("anon@entitlements.example.com"), "Anon Brand", plan="BASIC")
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)

    on_store = await platform.get("/api/v1/admin/marketing/campaigns", headers={"Host": f"{brand.subdomain}.localhost"})
    no_host = await platform.get("/api/v1/admin/marketing/campaigns")

    assert on_store.status_code == 401  # authentication first, never FEATURE_NOT_IN_PLAN
    assert no_host.status_code == 404


async def test_an_upgrade_unlocks_at_once_and_a_downgrade_locks_again(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("flip@entitlements.example.com"), "Flip Brand", plan="BASIC")
    path = "/api/v1/admin/coupons"
    assert (await platform.get(path, headers=brand.headers)).status_code == 403

    await SubscriptionService(session, brand.id).change_plan("PRO", SubscriptionStatus.ACTIVE)
    assert (await platform.get(path, headers=brand.headers)).status_code == 200

    await SubscriptionService(session, brand.id).change_plan("BASIC", SubscriptionStatus.ACTIVE)
    assert (await platform.get(path, headers=brand.headers)).status_code == 403


async def test_basic_stores_offer_guest_checkout_only(platform, make_merchant, make_brand, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "otp_provider", "mock")
    methods = {}
    for plan in ("BASIC", "PRO"):
        brand = await make_brand(await make_merchant(f"{plan.lower()}-methods@entitlements.example.com"), f"{plan} Methods", plan=plan)
        await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
        response = await platform.get("/api/v1/storefront/auth-methods", headers={"Host": f"{brand.subdomain}.localhost"})
        methods[plan] = response.json()["data"]

    assert methods["BASIC"]["guest_checkout"] is True  # Basic: guest orders only
    assert not any(methods["BASIC"][m] for m in ("email_password", "google", "phone_otp"))
    assert methods["PRO"]["guest_checkout"] is True and methods["PRO"]["email_password"] is True
    assert methods["PRO"]["phone_otp"] is False  # SMS OTP is not included right now


async def test_the_store_tells_the_storefront_whether_shoppers_can_sign_in(platform, make_merchant, make_brand):
    seen = {}
    for plan in ("BASIC", "PRO"):
        brand = await make_brand(await make_merchant(f"{plan.lower()}-resolve@entitlements.example.com"), f"{plan} Resolve", plan=plan)
        await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
        response = await platform.get("/api/v1/storefront/resolve", headers={"Host": f"{brand.subdomain}.localhost"})
        seen[plan] = response.json()["data"]["customer_accounts"]
    assert seen == {"BASIC": False, "PRO": True}


async def test_basic_shoppers_cannot_sign_in_with_email_or_google(platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("basic-login@entitlements.example.com"), "Basic Login", plan="BASIC")
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
    host = {"Host": f"{brand.subdomain}.localhost"}

    login = await platform.post("/api/v1/auth/email/login", json={"email": "a@b.example.com", "password": "Whatever-123"}, headers=host)
    google = await platform.post("/api/v1/auth/google/login", json={"credential": "x"}, headers=host)

    for response in (login, google):
        assert response.status_code == 403, response.text
        assert response.json()["error"]["details"][0]["feature"] == "customer_accounts"
