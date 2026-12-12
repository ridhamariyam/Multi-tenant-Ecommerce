"""Plan × gated feature × endpoint: allowed plans get 2xx, the others FEATURE_NOT_IN_PLAN.

Every call goes straight to the API with the brand's own token, the way a
script (not the console) would: the server is the only gate.
"""

from __future__ import annotations

import pytest

from app.subscriptions.constants import ALL_FEATURES, COMING_SOON_FEATURES, Feature, SubscriptionStatus
from app.subscriptions.models import CustomPlanTerms
from app.subscriptions.service import SubscriptionService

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
}  # fmt: skip

# Every gated feature (Basic has none) has at least one endpoint in the matrix,
# except the two that only drive background jobs (tested in test_plan_limits.py)
# and the ones the theme editor and support queue will expose; those join the
# matrix with their endpoints.
JOB_ONLY = {Feature.ABANDONED_CART_EMAILS, Feature.REVIEW_REQUEST_EMAILS}
NO_ENDPOINT_YET = {
    Feature.THEME_EDITOR, Feature.THEME_ADVANCED_SECTIONS, Feature.THEME_CUSTOM_CSS, Feature.PRIORITY_SUPPORT,
    Feature.AI_CHAT, Feature.FIRST_MONTH_REFUND,
}  # fmt: skip


def test_every_gated_feature_is_in_the_matrix():
    gated = set(Feature)
    assert gated - JOB_ONLY - NO_ENDPOINT_YET == set(ENDPOINTS)


def test_each_plan_has_its_features():
    from app.subscriptions.constants import DEFAULT_PLANS

    on = {p["code"]: {k for k, v in p["features"].items() if v} for p in DEFAULT_PLANS}
    pro_only = {
        Feature.THEME_ADVANCED_SECTIONS.value, Feature.THEME_CUSTOM_CSS.value, Feature.PRIORITY_SUPPORT.value,
        Feature.AI_CHAT.value, Feature.FIRST_MONTH_REFUND.value,
    }  # fmt: skip
    assert on["BASIC"] == set()
    assert on["GROWTH"] == {f.value for f in Feature} - pro_only
    # Pro leaves out what doesn't work live yet (AI chat and studio, Shiprocket, phone OTP, Sheets).
    assert on["PRO"] == {f.value for f in Feature} - {f.value for f in COMING_SOON_FEATURES}
    assert on["CUSTOM"] == on["PLATFORM"] == {f.value for f in Feature}


def test_lookbooks_start_at_growth_and_are_limited_by_count():
    from app.subscriptions.constants import DEFAULT_PLANS, FEATURE_DESCRIPTIONS, PRO_ONLY_FEATURES

    plans = {p["code"]: p for p in DEFAULT_PLANS}
    assert not plans["BASIC"]["features"][Feature.LOOKBOOKS.value]
    assert all(plans[c]["features"][Feature.LOOKBOOKS.value] for c in ("GROWTH", "PRO", "CUSTOM", "PLATFORM"))
    assert {c: plans[c]["published_look_limit"] for c in ("BASIC", "GROWTH", "PRO")} == {"BASIC": 0, "GROWTH": 10, "PRO": None}
    # The Pro-only sections are video and size chart; the lookbook section is not one of them.
    assert Feature.LOOKBOOKS not in PRO_ONLY_FEATURES
    assert "ookbook" not in FEATURE_DESCRIPTIONS[Feature.THEME_ADVANCED_SECTIONS.value]


PLANS = {
    # plan setup -> features it must allow
    "TRIAL": set(),
    "BASIC": set(),
    "GROWTH": set(ENDPOINTS),
    "PRO": set(ENDPOINTS) - COMING_SOON_FEATURES,
    "CUSTOM_ALL": set(ENDPOINTS),
    "CUSTOM_SHIPROCKET_ONLY": {Feature.SHIPROCKET},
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
        features = ALL_FEATURES if plan == "CUSTOM_ALL" else {f: f == Feature.SHIPROCKET.value for f in ALL_FEATURES}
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
        await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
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
        # The cheapest plan on sale that unlocks it, for an upgrade card: none while only Basic is on sale.
        assert detail["upgrade_plan"] is None and detail.get("upgrade_monthly_price") is None


async def test_an_anonymous_caller_gets_no_plan_hint(platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("anon@entitlements.example.com"), "Anon Brand", plan="BASIC")
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)

    on_store = await platform.get("/api/v1/admin/marketing/campaigns", headers={"Host": f"{brand.subdomain}.localhost"})
    no_host = await platform.get("/api/v1/admin/marketing/campaigns")

    assert on_store.status_code == 401  # authentication first, never FEATURE_NOT_IN_PLAN
    assert no_host.status_code == 404


async def test_an_upgrade_unlocks_at_once_and_a_downgrade_locks_again(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("flip@entitlements.example.com"), "Flip Brand", plan="BASIC")
    path = "/api/v1/admin/shipping/provider/account"
    assert (await platform.get(path, headers=brand.headers)).status_code == 403

    await SubscriptionService(session, brand.id).change_plan("GROWTH", SubscriptionStatus.ACTIVE)
    assert (await platform.get(path, headers=brand.headers)).status_code == 200

    await SubscriptionService(session, brand.id).change_plan("BASIC", SubscriptionStatus.ACTIVE)
    assert (await platform.get(path, headers=brand.headers)).status_code == 403


async def test_basic_stores_offer_guest_checkout_only(platform, make_merchant, make_brand, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "otp_provider", "mock")
    methods = {}
    for plan in ("BASIC", "GROWTH"):
        brand = await make_brand(await make_merchant(f"{plan.lower()}-methods@entitlements.example.com"), f"{plan} Methods", plan=plan)
        await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
        response = await platform.get("/api/v1/storefront/auth-methods", headers={"Host": f"{brand.subdomain}.localhost"})
        methods[plan] = response.json()["data"]

    assert methods["BASIC"]["guest_checkout"] is True  # Basic: guest orders only
    assert not any(methods["BASIC"][m] for m in ("email_password", "google", "phone_otp"))
    assert methods["GROWTH"]["guest_checkout"] is True and methods["GROWTH"]["email_password"] is True
    assert methods["GROWTH"]["phone_otp"] is True


async def test_the_store_tells_the_storefront_whether_shoppers_can_sign_in(platform, make_merchant, make_brand):
    seen = {}
    for plan in ("BASIC", "GROWTH"):
        brand = await make_brand(await make_merchant(f"{plan.lower()}-resolve@entitlements.example.com"), f"{plan} Resolve", plan=plan)
        await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
        response = await platform.get("/api/v1/storefront/resolve", headers={"Host": f"{brand.subdomain}.localhost"})
        seen[plan] = response.json()["data"]["customer_accounts"]
    assert seen == {"BASIC": False, "GROWTH": True}


async def test_basic_shoppers_cannot_sign_in_with_email_or_google(platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("basic-login@entitlements.example.com"), "Basic Login", plan="BASIC")
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
    host = {"Host": f"{brand.subdomain}.localhost"}

    login = await platform.post("/api/v1/auth/email/login", json={"email": "a@b.example.com", "password": "Whatever-123"}, headers=host)
    google = await platform.post("/api/v1/auth/google/login", json={"credential": "x"}, headers=host)

    for response in (login, google):
        assert response.status_code == 403, response.text
        assert response.json()["error"]["details"][0]["feature"] == "customer_accounts"
