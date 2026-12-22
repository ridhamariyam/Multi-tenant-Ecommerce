"""Operators: the Custom plan per brand, plan editing and plan tax. All audited."""

from __future__ import annotations

from sqlalchemy import select

from app.audit.models import AuditLog
from app.subscriptions.constants import FEATURES
from app.subscriptions.models import PlatformAuditEvent

ADMIN = "/api/v1/platform/admin"
BILLING = "/api/v1/brand/billing"

TERMS = {
    "monthly_price": 1250000, "yearly_price": 12500000, "setup_fee": 0, "product_limit": 25000,
    "staff_limit": 20, "monthly_message_quota": 20000, "monthly_ai_images": 200,
    "features": {f: f != "ai_studio" for f in FEATURES}, "note": "Wholesale chain, quoted 2026-11-21",
}  # fmt: skip


async def test_the_public_price_list_hides_custom(platform):
    plans = (await platform.get("/api/v1/plans")).json()["data"]

    assert [p["code"] for p in plans] == ["BASIC", "PRO"]  # Basic and Pro on sale; Custom is quoted


async def test_an_operator_sets_a_custom_quote_and_it_applies_and_is_audited(platform, session, make_merchant, make_brand):
    admin = await make_merchant("ops@platform.example.com", platform_admin=True)
    brand = await make_brand(await make_merchant("chain@brands.example.com"), "Big Chain", plan="BASIC")

    saved = await platform.put(f"{ADMIN}/brands/{brand.id}/custom-terms", json=TERMS, headers=admin.headers)
    assigned = await platform.put(f"{ADMIN}/brands/{brand.id}/plan", json={"plan_code": "CUSTOM", "billing_period": "yearly"}, headers=admin.headers)
    billing = (await platform.get(BILLING, headers=brand.headers)).json()["data"]

    assert saved.status_code == 200 and assigned.status_code == 200, (saved.text, assigned.text)
    effective = billing["effective_plan"]
    assert effective["code"] == "CUSTOM" and effective["monthly_price"] == 1250000 and effective["yearly_price"] == 12500000
    assert effective["product_limit"] == 25000 and effective["staff_limit"] == 20
    # Extras can be switched on for a Custom client; features not offered right now
    # (Shiprocket, AI) and the first-month money-back never are.
    assert effective["features"]["customer_tags"] is True and effective["features"]["email_campaigns"] is True
    assert effective["features"]["ai_studio"] is False and effective["features"]["shiprocket"] is False
    assert effective["features"]["first_month_refund"] is False
    assert effective["features"]["lookbooks"] is False and effective["features"]["ads_tracking"] is False  # removed
    assert billing["subscription"]["billing_period"] == "yearly"
    # Custom terms gate the API like any plan.
    assert (await platform.get("/api/v1/admin/ai/jobs", headers=brand.headers)).status_code == 403
    assert (await platform.get("/api/v1/admin/shipping/provider/account", headers=brand.headers)).status_code == 403

    events = (await session.scalars(select(PlatformAuditEvent).where(PlatformAuditEvent.tenant_id == brand.id))).all()
    assert {e.action for e in events} == {"plan.custom_terms", "plan.assigned"}
    terms_event = next(e for e in events if e.action == "plan.custom_terms")
    assert terms_event.actor_email == "ops@platform.example.com" and terms_event.changes["monthly_price"]["to"] == 1250000
    brand_log = (await session.scalars(select(AuditLog.action).where(AuditLog.tenant_id == brand.id))).all()
    assert "plan.custom_terms" in brand_log and "plan.assigned" in brand_log


async def test_custom_terms_are_operator_only(platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("sneaky@brands.example.com"), "Sneaky", plan="BASIC")

    by_owner = await platform.put(f"{ADMIN}/brands/{brand.id}/custom-terms", json=TERMS, headers=brand.owner.headers)
    by_brand_token = await platform.put(f"{ADMIN}/brands/{brand.id}/custom-terms", json=TERMS, headers=brand.headers)

    assert by_owner.status_code == 403 and by_brand_token.status_code in (401, 403)


async def test_custom_can_never_be_listed_publicly(platform, make_merchant):
    admin = await make_merchant("ops2@platform.example.com", platform_admin=True)
    custom = next(p for p in (await platform.get(f"{ADMIN}/plans", headers=admin.headers)).json()["data"] if p["code"] == "CUSTOM")

    response = await platform.put(f"{ADMIN}/plans/CUSTOM", json={**custom, "is_public": True}, headers=admin.headers)

    assert response.status_code == 400


async def test_editing_a_plan_is_audited(platform, session, make_merchant):
    admin = await make_merchant("ops3@platform.example.com", platform_admin=True)
    growth = next(p for p in (await platform.get(f"{ADMIN}/plans", headers=admin.headers)).json()["data"] if p["code"] == "GROWTH")

    saved = await platform.put(f"{ADMIN}/plans/GROWTH", json={**growth, "monthly_message_quota": 1500}, headers=admin.headers)

    assert saved.status_code == 200 and saved.json()["data"]["monthly_message_quota"] == 1500
    event = await session.scalar(select(PlatformAuditEvent).where(PlatformAuditEvent.action == "plan.updated"))
    assert event.entity_id == "GROWTH" and event.changes == {"monthly_message_quota": {"from": 0, "to": 1500}}


async def test_the_plan_tax_is_a_platform_setting_and_there_is_no_trial(platform, session, make_merchant, make_brand):
    admin = await make_merchant("ops4@platform.example.com", platform_admin=True)
    defaults = (await platform.get(f"{ADMIN}/settings", headers=admin.headers)).json()["data"]

    saved = await platform.put(f"{ADMIN}/settings", json={"trial_days": 10, "plan_tax_percent": "0"}, headers=admin.headers)
    brand = await make_brand(await make_merchant("later@brands.example.com"), "Later Brand", plan="TRIAL")
    billing = (await platform.get(BILLING, headers=brand.headers)).json()["data"]

    assert defaults == {"trial_days": 7, "plan_tax_percent": "0.00", "default_commission": 15000}
    assert saved.status_code == 200
    assert (billing["trial_days_left"], billing["not_paid_yet"]) == (None, True)
    event = await session.scalar(select(PlatformAuditEvent).where(PlatformAuditEvent.action == "settings.updated"))
    assert event.changes["trial_days"] == {"from": 7, "to": 10}
