"""Parked platform features (Shiprocket, AI studio) behind flags that default to off.

Requirement 2026-12-08: keep the code, hide it. While a flag is off its
endpoints answer FEATURE_DISABLED (whatever the plan), its scheduled jobs
don't run, and plan tables, billing, packs, the setup checklist and the
integrations list leave it out. Manual courier/tracking on orders keeps working.
The rest of the suite runs with the flags forced on (tests/conftest.py).
"""

from __future__ import annotations

import pytest

from app.core import flags
from app.core.config import get_settings

SHIPROCKET_PATHS = [
    "/api/v1/admin/shipping/provider",
    "/api/v1/admin/shipping/provider/account",
]
AI_PATHS = ["/api/v1/admin/ai/jobs", "/api/v1/admin/ai/credits"]


@pytest.fixture
def parked(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "feature_shiprocket", False)
    monkeypatch.setattr(settings, "feature_ai_studio", False)
    return settings


def test_flags_default_to_off():
    from app.core.config import Settings

    fields = Settings.model_fields
    assert fields["feature_shiprocket"].default is False
    assert fields["feature_ai_studio"].default is False


async def test_parked_endpoints_answer_feature_disabled_even_on_pro(parked, platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("parked@flags.example.com"), "Parked Pro", plan="PRO")

    for path in SHIPROCKET_PATHS + AI_PATHS:
        response = await platform.get(path, headers=brand.headers)
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "FEATURE_DISABLED", path


async def test_flags_endpoint_is_public_and_reports_the_state(parked, platform):
    off = await platform.get("/api/v1/platform/flags")
    parked.feature_ai_studio = True
    on = await platform.get("/api/v1/platform/flags")

    assert off.status_code == 200
    assert (off.json()["data"]["shiprocket"], off.json()["data"]["ai_studio"]) == (False, False)
    assert (on.json()["data"]["shiprocket"], on.json()["data"]["ai_studio"]) == (False, True)
    assert {"whatsapp_api", "sms_otp", "video_uploads", "free_domains", "razorpay_oauth"} <= set(off.json()["data"])


async def test_billing_hides_parked_features_limits_and_packs(parked, platform, session, make_merchant, make_brand):
    from sqlalchemy import update

    from app.subscriptions.models import SubscriptionPlan

    brand = await make_brand(await make_merchant("billing@flags.example.com"), "Parked Billing", plan="GROWTH")

    async def billing():
        return (await platform.get("/api/v1/brand/billing", headers=brand.headers)).json()["data"]

    none_included = await billing()  # today's plans include no old-style messages: no meter and no pack to buy
    assert none_included["packs"] == [] and "messages" not in {l["key"] for l in none_included["limits"]}
    await session.execute(update(SubscriptionPlan).where(SubscriptionPlan.code == "GROWTH").values(monthly_message_quota=100))
    await session.commit()
    data = await billing()
    pack = await platform.post("/api/v1/brand/billing/packs/AI_IMAGES_50/checkout", headers=brand.headers)

    keys = {f["key"] for f in data["features"]}
    assert "shiprocket" not in keys and "ai_studio" not in keys and "customer_tags" in keys
    assert "ai_images" not in {l["key"] for l in data["limits"]}
    assert {p["kind"] for p in data["packs"]} == {"message"}
    assert pack.status_code == 403 and pack.json()["error"]["code"] == "FEATURE_DISABLED"


async def test_setup_checklist_and_integrations_leave_out_shiprocket(parked, platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("setup@flags.example.com"), "Parked Setup", plan="GROWTH")

    setup = (await platform.get("/api/v1/brand/setup", headers=brand.headers)).json()["data"]
    integrations = (await platform.get("/api/v1/admin/integrations", headers=brand.headers)).json()["data"]

    assert not {"shiprocket", "pickup"} & {i["key"] for i in setup["items"]}
    assert "shiprocket" not in {i["key"] for i in integrations}


def test_the_tracking_sync_job_does_not_run_while_shiprocket_is_off(parked):
    from app.commands import scheduler

    names = {job.name for job in scheduler._jobs()}
    parked.feature_shiprocket = True
    names_on = {job.name for job in scheduler._jobs()}

    assert "shipment-sync" not in names and "shipment-sync" in names_on


async def test_background_jobs_see_parked_features_as_missing(parked, session, make_merchant, make_brand):
    from app.subscriptions.constants import Feature
    from app.subscriptions.entitlements import has_feature

    brand = await make_brand(await make_merchant("jobs@flags.example.com"), "Parked Jobs", plan="GROWTH")

    assert await has_feature(session, brand.id, Feature.SHIPROCKET) is False
    assert await has_feature(session, brand.id, Feature.AI_STUDIO) is False
    assert await has_feature(session, brand.id, Feature.COUPONS) is True
    assert flags.disabled_features() == {"shiprocket", "ai_studio", "ai_chat"}
