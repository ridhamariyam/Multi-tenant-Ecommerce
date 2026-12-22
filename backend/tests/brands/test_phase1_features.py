"""Phase 1C (22 Dec 2026): coupons on Basic and Pro; store Pixel, Analytics and lookbooks removed
from every plan (saved data kept); product feed and email campaigns hidden until they can be billed."""

from __future__ import annotations

import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import select, text

from app.core.config import get_settings
from app.looks.models import Look
from app.media.models import MediaAsset
from app.stores.models import Store
from app.subscriptions.constants import (
    BASIC_FEATURES,
    CUSTOM_ALLOWED_FEATURES,
    DEFAULT_PLANS,
    EXTRA_FEATURES,
    NEVER_FEATURES,
    PRO_FEATURES,
    Feature,
    SubscriptionStatus,
)
from app.subscriptions.models import BrandSubscription, SubscriptionPlan
from app.subscriptions.service import SubscriptionService, ensure_default_plans
from app.themes.constants import TEMPLATES
from app.themes.presets import preset
from app.themes.schemas import ThemeDocument
from tests.brands.conftest import open_store

BILLING = "/api/v1/brand/billing"
COUPONS = "/api/v1/admin/coupons"
RESOLVE = "/api/v1/storefront/resolve"
REMOVED = {Feature.ADS_TRACKING, Feature.LOOKBOOKS}
WAITING = {Feature.PRODUCT_FEED, Feature.EMAIL_CAMPAIGNS}
MIGRATION = Path(__file__).parents[2] / "migrations/versions/c5e7a9b1d3f6_plan_features.py"


def _host(brand) -> dict:
    return {"Host": f"{brand.subdomain}.localhost"}


@pytest.fixture
def extras_off(monkeypatch):
    """As on the live site: extras that can't be billed yet are hidden."""
    monkeypatch.setattr(get_settings(), "feature_paid_extras", False)


# --------------------------------------------------------------- coupons


@pytest.mark.parametrize("plan", ["BASIC", "PRO"])
async def test_basic_and_pro_make_coupons_and_shoppers_get_the_coupon_field(plan, platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant(f"c-{plan.lower()}@features.example.com"), f"Coupons {plan}", plan=plan)
    await open_store(session, brand)

    made = await platform.post(COUPONS, json={"code": "ONAM10", "discount_type": "PERCENTAGE", "discount_value": "10"}, headers=brand.headers)
    features = (await platform.get(RESOLVE, headers=_host(brand))).json()["data"]["features"]

    assert made.status_code == 200, made.text
    assert features["coupons"] is True


async def test_basic_keeps_its_simple_dashboard_with_coupons(platform, make_merchant, make_brand):
    basic = await make_brand(await make_merchant("simple@features.example.com"), "Simple", plan="BASIC")
    pro = await make_brand(await make_merchant("full@features.example.com"), "Full", plan="PRO")

    on_basic = (await platform.get(BILLING, headers=basic.headers)).json()["data"]
    on_pro = (await platform.get(BILLING, headers=pro.headers)).json()["data"]

    assert on_basic["is_basic"] is True and "coupons" in on_basic["enabled_features"]
    assert on_pro["is_basic"] is False


# ------------------------------------------ Pixel, Analytics and lookbooks


def test_pixel_analytics_and_lookbooks_are_on_no_plan():
    assert REMOVED <= NEVER_FEATURES
    assert not REMOVED & (BASIC_FEATURES | PRO_FEATURES | EXTRA_FEATURES | CUSTOM_ALLOWED_FEATURES)
    for plan in DEFAULT_PLANS:
        assert not any(plan["features"][f.value] for f in REMOVED), plan["code"]


async def test_removed_features_stay_off_and_unlisted_even_when_switched_on_by_hand(platform, session, make_merchant, make_brand):
    brand = await make_brand(
        await make_merchant("byhand@features.example.com"), "By Hand", plan="PRO", features=("ads_tracking", "lookbooks")
    )

    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    admin = await make_merchant("ops@features.example.com", platform_admin=True)
    listed = {f["key"] for f in (await platform.get("/api/v1/platform/admin/features", headers=admin.headers)).json()["data"]}

    removed = {f.value for f in REMOVED}
    assert not removed & set(data["enabled_features"]) and not removed & {f["key"] for f in data["features"]}
    assert not removed & listed
    assert "published_looks" not in {row["key"] for row in data["limits"]}


async def test_saved_tracking_ids_are_kept_but_never_reach_the_store(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("ids@features.example.com"), "Saved Ids", plan="PRO")
    await open_store(session, brand)
    store = await session.scalar(select(Store).where(Store.tenant_id == brand.id))
    store.meta_pixel_id, store.ga_measurement_id = "123456789012345", "G-ABC123XYZ"
    await session.commit()

    response = await platform.get(RESOLVE, headers=_host(brand))
    screen = await platform.get("/api/v1/brand/ads-tracking", headers=brand.headers)
    await session.refresh(store)

    assert response.status_code == 200
    assert "123456789012345" not in response.text and "G-ABC123XYZ" not in response.text
    assert screen.status_code == 404
    assert (store.meta_pixel_id, store.ga_measurement_id) == ("123456789012345", "G-ABC123XYZ")


async def test_saved_lookbooks_are_kept_unchanged_through_a_plan_change_and_never_shown(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("looks@features.example.com"), "Saved Looks", plan="PRO")
    await open_store(session, brand)
    cover = MediaAsset(
        tenant_id=brand.id, kind="STOREFRONT", visibility="PUBLIC", storage_key=f"{brand.id}/cover.png",
        url="https://media.example/cover.png", content_type="image/png", size_bytes=10, width=60, height=90,
    )  # fmt: skip
    session.add(cover)
    await session.flush()
    look = Look(
        tenant_id=brand.id, title="Old look", slug="old-look", status="PUBLISHED",
        published_at=datetime.now(timezone.utc), cover_asset_id=cover.id,
    )  # fmt: skip
    session.add(look)
    await session.commit()

    await SubscriptionService(session, brand.id).change_plan("BASIC", SubscriptionStatus.ACTIVE)
    await session.refresh(look)

    assert look.status == "PUBLISHED" and look.published_at is not None
    assert (await platform.get("/api/v1/storefront/looks", headers=_host(brand))).status_code == 404
    assert (await platform.get("/api/v1/admin/looks", headers=brand.headers)).status_code == 404


@pytest.mark.parametrize("template", TEMPLATES)
def test_no_template_starts_with_a_lookbook_section(template):
    assert "lookbook" not in {s["type"] for s in preset(template)["sections"]}


def test_a_design_saved_with_a_lookbook_section_still_opens():
    document = preset("classic")
    document["sections"].append({"id": "old-looks", "type": "lookbook", "enabled": True, "settings": {"title": "Shop the look", "limit": 3}})
    assert ThemeDocument.model_validate(document).sections[-1].type == "lookbook"


# ---------------------------------- product feed and email campaigns (Phase 3)


def test_the_product_feed_is_an_extra_not_part_of_pro():
    assert WAITING <= EXTRA_FEATURES
    assert not WAITING & (BASIC_FEATURES | PRO_FEATURES)


async def test_extras_that_cannot_be_billed_yet_are_hidden_even_if_switched_on(extras_off, platform, make_merchant, make_brand):
    brand = await make_brand(
        await make_merchant("wait@features.example.com"), "Waiting", plan="PRO", features=("product_feed", "email_campaigns")
    )

    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    admin = await make_merchant("ops@features.example.com", platform_admin=True)
    listed = {f["key"] for f in (await platform.get("/api/v1/platform/admin/features", headers=admin.headers)).json()["data"]}
    feed = await platform.get("/api/v1/brand/product-feed", headers=brand.headers)
    campaigns = await platform.get("/api/v1/admin/marketing/campaigns", headers=brand.headers)

    waiting = {f.value for f in WAITING}
    assert not waiting & set(data["enabled_features"]) and not waiting & listed
    assert feed.status_code == campaigns.status_code == 403
    assert feed.json()["error"]["code"] == campaigns.json()["error"]["code"] == "FEATURE_DISABLED"


def test_the_extras_switch_is_off_unless_set():
    from app.core.config import Settings

    assert Settings.model_fields["feature_paid_extras"].default is False


# ------------------------------------------------------------- live database


def _statements(step: str) -> list[str]:
    spec = importlib.util.spec_from_file_location("plan_features", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    ran: list[str] = []
    module.op = type("Op", (), {"execute": staticmethod(ran.append)})
    getattr(module, step)()
    return ran


async def test_the_feature_migration_changes_the_plans_can_be_undone_and_leaves_store_switches_alone(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("kept@features.example.com"), "Kept Switches", plan="BASIC", features=("coupons",))
    await ensure_default_plans(session)
    before = {"BASIC": (False, False), "PRO": (True, True), "CUSTOM": (True, True)}
    for code, (coupons, feed) in before.items():
        plan = await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
        plan.features = {**plan.features, "coupons": coupons, "product_feed": feed}
    await session.flush()

    async def rows() -> dict:
        found = await session.execute(text(
            "SELECT code, (features->>'coupons')::bool, (features->>'product_feed')::bool, features->>'customer_accounts'"
            " FROM subscription_plans WHERE code IN ('BASIC', 'PRO', 'CUSTOM')"
        ))  # fmt: skip
        return {code: (c, f, accounts) for code, c, f, accounts in found.all()}

    for sql in _statements("upgrade"):
        await session.execute(text(sql))
    assert await rows() == {"BASIC": (True, False, "false"), "PRO": (True, False, "true"), "CUSTOM": (True, False, "true")}
    overrides = await session.scalar(select(BrandSubscription.feature_overrides).where(BrandSubscription.tenant_id == brand.id))
    assert overrides == {"coupons": True}
    for sql in _statements("downgrade"):
        await session.execute(text(sql))
    assert {code: row[:2] for code, row in (await rows()).items()} == before
    await session.rollback()
