"""A store that signed up on ecommee.online goes live the first time only through the
platform team's Make live; stores the team set up publish freely once something is paid; AUTO_LIVE_SUBDOMAINS
only applies to the team's "set up a store for a client" action."""

from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import unquote

import pytest

from app.core.config import get_settings
from tests.brands.test_onboarding import COMPLETE

APP = "/api/v1/brand/application"
STORE = "/api/v1/brand/store"
PUBLISH = "/api/v1/brand/store/publish"
ADMIN = "/api/v1/platform/admin"
AUTH = "/api/v1/platform/auth"
NEW_PASSWORD = "the-clients-own-passphrase"
CLIENT = {
    "owner_name": "Ready Owner",
    "owner_email": "ready@clients.example",
    "store_name": "Ready Made",
    "subdomain": "readymade",
}


async def _signed_up(platform, make_merchant, make_brand, email: str, status: str):
    """A self-signed-up brand whose sign-up is at `status`."""
    brand = await make_brand(await make_merchant(email), "Signed Up Shop", plan="TRIAL")
    assert (await platform.put(APP, json={"answers": COMPLETE, "plan_code": "BASIC"}, headers=brand.headers)).status_code == 200
    if status in ("SUBMITTED", "CHANGES_REQUESTED"):
        assert (await platform.post(f"{APP}/submit", headers=brand.headers)).status_code == 200
    if status == "CHANGES_REQUESTED":
        ops = await make_merchant(f"ops-{email}", platform_admin=True)
        asked = await platform.post(f"{ADMIN}/applications/{brand.id}/changes", json={"note": "Add a logo"}, headers=ops.headers)
        assert asked.status_code == 200, asked.text
    return brand


@pytest.mark.parametrize(
    ("status", "words"),
    [("DRAFT", "Finish your store details"), ("SUBMITTED", "with our team for review"), ("CHANGES_REQUESTED", "asked for a few changes")],
)
async def test_publish_is_refused_until_the_team_makes_a_signed_up_store_live(platform, make_merchant, make_brand, status, words):
    brand = await _signed_up(platform, make_merchant, make_brand, f"{status.lower()}@guard.example.com", status)

    refused = await platform.post(PUBLISH, json={"published": True}, headers=brand.headers)
    store = (await platform.get(STORE, headers=brand.headers)).json()["data"]

    assert refused.status_code == 409, refused.text
    assert refused.json()["error"]["code"] == "STORE_AWAITING_REVIEW"
    assert words in refused.json()["message"]
    assert store["published"] is False and words in store["publish_blocked"]


async def test_unpublishing_is_never_refused(platform, make_merchant, make_brand):
    brand = await _signed_up(platform, make_merchant, make_brand, "off@guard.example.com", "SUBMITTED")

    response = await platform.post(PUBLISH, json={"published": False}, headers=brand.headers)

    assert response.status_code == 200, response.text


async def test_after_make_live_the_owner_can_unpublish_and_publish_again(platform, make_merchant, make_brand):
    brand = await _signed_up(platform, make_merchant, make_brand, "live@guard.example.com", "SUBMITTED")
    ops = await make_merchant("ops-live@guard.example.com", platform_admin=True)

    live = await platform.post(f"{ADMIN}/applications/{brand.id}/live", json={"confirm_unpaid": True}, headers=ops.headers)
    off = await platform.post(PUBLISH, json={"published": False}, headers=brand.headers)
    on = await platform.post(PUBLISH, json={"published": True}, headers=brand.headers)

    assert live.status_code == 200, live.text
    assert off.status_code == 200 and on.status_code == 200, on.text
    assert on.json()["data"]["published"] is True and on.json()["data"]["publish_blocked"] is None


async def _setup_fee_paid(platform, admin, brand_id):
    body = {"kind": "setup_fee", "plan_code": "BASIC", "billing_period": "monthly", "amount": 50000, "reference": f"UPI-{brand_id}", "paid_at": datetime.now(timezone.utc).isoformat()}
    paid = await platform.post(f"{ADMIN}/brands/{brand_id}/payments", json=body, headers=admin.headers)
    assert paid.status_code == 201, paid.text


async def test_a_store_the_team_set_up_publishes_freely_once_paid(platform, make_merchant, make_brand):
    # No sign-up row: brands made by the platform team (or before sign-up existed).
    brand = await make_brand(await make_merchant("plain@guard.example.com"), "Plain Shop", plan="TRIAL")
    await _setup_fee_paid(platform, await make_merchant("ops-plain@guard.example.com", platform_admin=True), brand.id)

    store = (await platform.get(STORE, headers=brand.headers)).json()["data"]
    response = await platform.post(PUBLISH, json={"published": True}, headers=brand.headers)

    assert store["publish_blocked"] is None
    assert response.status_code == 200, response.text
    assert response.json()["data"]["published"] is True


async def test_an_operator_created_client_store_can_publish(platform, make_merchant):
    ops = await make_merchant("ops-client@guard.example.com", platform_admin=True)
    created = await platform.post(f"{ADMIN}/clients", json=CLIENT, headers=ops.headers)
    assert created.status_code == 201, created.text
    body = created.json()["data"]
    assert body["brand"]["store"]["published"] is False  # not listed in AUTO_LIVE_SUBDOMAINS
    token = unquote(body["set_password_link"].split("token=", 1)[1])

    await _setup_fee_paid(platform, ops, body["brand"]["brand"]["id"])

    # The client sets a password from the link, signs in and publishes the store themselves.
    assert (await platform.post(f"{AUTH}/password/reset", json={"token": token, "password": NEW_PASSWORD})).status_code == 200
    login = await platform.post(f"{AUTH}/login", json={"email": CLIENT["owner_email"], "password": NEW_PASSWORD})
    owner = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
    switched = await platform.post(f"/api/v1/brands/{body['brand']['brand']['id']}/switch", headers=owner)
    brand = {"Authorization": f"Bearer {switched.json()['data']['access_token']}"}
    published = await platform.post(PUBLISH, json={"published": True}, headers=brand)

    assert published.status_code == 200, published.text
    assert published.json()["data"]["published"] is True


async def test_auto_live_applies_only_to_the_teams_client_store_action(platform, session, make_merchant, monkeypatch):
    monkeypatch.setattr(get_settings(), "auto_live_subdomains", " readymade , selfmade ")
    ops = await make_merchant("ops-auto@guard.example.com", platform_admin=True)

    by_team = await platform.post(f"{ADMIN}/clients", json=CLIENT, headers=ops.headers)
    stranger = await make_merchant("stranger@guard.example.com")
    by_stranger = await platform.post(
        "/api/v1/brands/register", json={"name": "Self Made", "subdomain": "selfmade"}, headers=stranger.headers
    )

    assert by_team.status_code == 201, by_team.text
    assert by_team.json()["data"]["brand"]["store"]["published"] is True
    assert by_stranger.status_code == 201, by_stranger.text
    assert by_stranger.json()["data"]["store"]["published"] is False
