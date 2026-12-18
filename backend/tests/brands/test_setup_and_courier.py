"""A brand's own Shiprocket account, its own tracking webhook, and the setup checklist."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.core.exceptions import ValidationError
from app.shipments import accounts, shiprocket
from app.shipments.accounts import CourierAccount

ACCOUNT = "/api/v1/admin/shipping/provider/account"
SETUP = "/api/v1/brand/setup"


@pytest.fixture
def shiprocket_login(monkeypatch):
    seen: list[tuple[str, str]] = []

    async def fake_check(email: str, password: str) -> None:
        seen.append((email, password))
        if password == "wrong":
            raise ValidationError("Shiprocket did not accept this API user.")

    monkeypatch.setattr(accounts, "check_login", fake_check)
    return seen


async def test_a_brand_connects_its_own_shiprocket_account(platform, session, make_merchant, make_brand, shiprocket_login):
    brand = await make_brand(await make_merchant("ship@brands.example.com"), "Ship Brand", plan="PRO", features=("shiprocket",))

    before = (await platform.get(ACCOUNT, headers=brand.headers)).json()["data"]
    refused = await platform.put(ACCOUNT, json={"api_email": "api@ship.example", "api_password": "wrong"}, headers=brand.headers)
    saved = await platform.put(ACCOUNT, json={"api_email": "API@ship.example", "api_password": "s3cret-pass"}, headers=brand.headers)

    data = saved.json()["data"]
    assert before["connected"] is False
    assert refused.status_code == 400
    assert saved.status_code == 200, saved.text
    assert data["connected"] is True and data["api_email"] == "api@ship.example"
    assert data["webhook_url"].endswith(f"/api/v1/courier-webhooks/tracking/{brand.id}")
    assert len(data["webhook_token"]) >= 32
    assert "s3cret-pass" not in saved.text  # the password never comes back
    row = await session.scalar(select(CourierAccount).where(CourierAccount.tenant_id == brand.id))
    assert "s3cret-pass" not in row.api_password_encrypted

    # The provider client now resolves this brand's login, and only for this brand.
    await accounts.prime(session, brand.id)
    assert shiprocket.credentials(brand.id).email == "api@ship.example"
    other = await make_brand(await make_merchant("other-ship@brands.example.com"), "Other Ship")
    assert shiprocket.is_configured(other.id) is False

    gone = await platform.delete(ACCOUNT, headers=brand.headers)
    assert gone.json()["data"]["connected"] is False


async def test_staff_without_settings_access_cannot_read_the_account(platform, make_merchant, make_brand):
    owner = await make_merchant("own-ship@brands.example.com")
    brand = await make_brand(owner, "Locked Ship")
    viewer = await make_merchant("viewer-ship@brands.example.com")
    await platform.post(f"/api/v1/brands/{brand.id}/members", json={"email": "viewer-ship@brands.example.com", "role": "PRODUCT_MANAGER"}, headers=owner.headers)
    switched = (await platform.post(f"/api/v1/brands/{brand.id}/switch", headers=viewer.headers)).json()["data"]

    response = await platform.get(ACCOUNT, headers={"Authorization": f"Bearer {switched['token']['access_token'] if 'token' in switched else switched['access_token']}"})

    assert response.status_code == 403


async def test_a_brand_webhook_needs_its_own_token_and_touches_only_its_shipments(
    platform, session, make_merchant, make_brand, shiprocket_login
):
    a = await make_brand(await make_merchant("hook-a@brands.example.com"), "Hook A", plan="PRO", features=("shiprocket",))
    b = await make_brand(await make_merchant("hook-b@brands.example.com"), "Hook B", plan="PRO", features=("shiprocket",))
    token_a = (await platform.put(ACCOUNT, json={"api_email": "a@ship.example", "api_password": "pass-a"}, headers=a.headers)).json()["data"]["webhook_token"]
    token_b = (await platform.put(ACCOUNT, json={"api_email": "b@ship.example", "api_password": "pass-b"}, headers=b.headers)).json()["data"]["webhook_token"]
    body = json.dumps({"awb": "AWB-UNKNOWN-1", "current_status": "DELIVERED", "shipment_status_id": 7}).encode()

    wrong = await platform.post(f"/api/v1/courier-webhooks/tracking/{a.id}", content=body, headers={"x-api-key": token_b, "Content-Type": "application/json"})
    missing = await platform.post(f"/api/v1/courier-webhooks/tracking/{a.id}", content=body, headers={"Content-Type": "application/json"})
    right = await platform.post(f"/api/v1/courier-webhooks/tracking/{a.id}", content=body, headers={"x-api-key": token_a, "Content-Type": "application/json"})

    assert wrong.status_code == 401 and missing.status_code == 401
    assert right.status_code == 200 and right.json()["data"]["result"] in ("unknown_awb", "ignored")


async def test_the_setup_checklist_tracks_what_is_missing(platform, session, make_merchant, make_brand, shiprocket_login):
    brand = await make_brand(await make_merchant("setup@brands.example.com"), "Setup Brand", plan="TRIAL")

    data = (await platform.get(SETUP, headers=brand.headers)).json()["data"]
    items = {i["key"]: i for i in data["items"]}

    assert data["ready_to_sell"] is False
    assert data["required_done"] < data["required_total"]
    for key in ("contact", "products", "plan", "publish"):
        assert items[key]["required"] is True and items[key]["done"] is False, key
    # A new store is not GST registered: nothing to set up for tax until it switches GST on.
    assert not {"gst", "tax_rates", "charges_tax"} & set(items)
    assert items["payments"]["path"] == "/integrations" and items["shiprocket"]["done"] is False
    assert items["delivery"]["done"] is True  # new brands get working defaults to review

    # Shiprocket is Growth-and-above (requirement 2026-11-21): refused on the Basic trial...
    refused = await platform.put(ACCOUNT, json={"api_email": "s@ship.example", "api_password": "pass-s"}, headers=brand.headers)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "FEATURE_NOT_IN_PLAN"
    # ...and connects once the store has it.
    from app.subscriptions.constants import SubscriptionStatus
    from app.subscriptions.service import SubscriptionService

    # Shiprocket is not offered right now; when it is, it is switched on per store.
    from sqlalchemy import update

    from app.subscriptions.models import BrandSubscription

    await SubscriptionService(session, brand.id).change_plan("PRO", SubscriptionStatus.ACTIVE)
    await session.execute(update(BrandSubscription).where(BrandSubscription.tenant_id == brand.id).values(feature_overrides={"shiprocket": True}))
    await session.commit()
    connected = await platform.put(ACCOUNT, json={"api_email": "s@ship.example", "api_password": "pass-s"}, headers=brand.headers)
    assert connected.status_code == 200, connected.text
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
    items = {i["key"]: i for i in (await platform.get(SETUP, headers=brand.headers)).json()["data"]["items"]}
    assert items["shiprocket"]["done"] is True and items["publish"]["done"] is True
