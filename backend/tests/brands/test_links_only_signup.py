"""Public sign-up switched off (FEATURE_PUBLIC_SIGNUP=false): new clients come only through a private link.

The rest of the suite runs with sign-up open (tests/conftest.py).
"""

from __future__ import annotations

import pytest

from app.core.config import Settings, get_settings
from tests.brands.test_client_join import _filled, _paid, _store
from tests.brands.test_client_links import admin  # noqa: F401  (a fixture)
from tests.brands.test_setup_fee_online import razorpay  # noqa: F401  (a fixture)

ACCOUNT = "/api/v1/platform/auth/register"
BRAND = "/api/v1/brands/register"
CLOSED = "PLATFORM_SIGNUP_CLOSED"


@pytest.fixture
def closed(monkeypatch):
    monkeypatch.setattr(get_settings(), "feature_public_signup", False)


def test_sign_up_is_closed_unless_switched_on():
    assert Settings.model_fields["feature_public_signup"].default is False


async def test_nobody_can_create_an_account_themselves(closed, platform):
    response = await platform.post(ACCOUNT, json={"email": "walkin@links.example.com", "password": "long-enough-pw", "name": "Walk In"})
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == CLOSED


async def test_someone_who_had_started_can_finish_with_their_first_store_only(closed, platform, make_merchant):
    started = await make_merchant("started@links.example.com")
    first = await platform.post(BRAND, json={"name": "Started Shop"}, headers=started.headers)
    assert first.status_code == 201, first.text
    second = await platform.post(BRAND, json={"name": "Second Shop"}, headers=started.headers)
    assert second.status_code == 403, second.text
    assert second.json()["error"]["code"] == CLOSED


async def test_a_pro_owner_cannot_add_another_brand(closed, platform, make_merchant, make_brand):
    owner = await make_merchant("pro-owner@links.example.com")
    await make_brand(owner, "Pro Shop", plan="PRO")
    response = await platform.post(BRAND, json={"name": "Pro Shop Two"}, headers=owner.headers)
    assert response.status_code == 403, response.text


async def test_a_salesperson_cannot_register_a_store_with_their_login(closed, platform, session, make_merchant):
    from app.lifecycle.models import Salesperson

    seller = await make_merchant("seller@links.example.com")
    session.add(Salesperson(name="Seller", account_id=seller.account.id))
    await session.commit()
    response = await platform.post(BRAND, json={"name": "Side Shop"}, headers=seller.headers)
    assert response.status_code == 403, response.text


async def test_an_existing_client_still_logs_in_and_saves_unfinished_details(closed, platform, make_merchant, make_brand):
    owner = await make_merchant("unfinished@links.example.com")
    brand = await make_brand(owner, "Unfinished Shop", plan="TRIAL")
    saved = await platform.put("/api/v1/brand/application", json={"answers": {"shop": {"town": "Kochi", "instagram": ""}}}, headers=brand.headers)
    assert saved.status_code == 200, saved.text


async def test_becoming_a_partner_stays_open(closed, platform):
    response = await platform.post("/api/v1/partner/auth/register", json={
        "email": "new@partner-links.example.com", "password": "long-enough-pw", "name": "New Partner", "accept_terms": True,
    })  # fmt: skip
    assert response.status_code == 201, response.text


async def test_the_flag_is_public(closed, platform):
    assert (await platform.get("/api/v1/platform/flags")).json()["data"]["public_signup"] is False


async def test_a_private_link_still_makes_the_store(closed, platform, session, admin, razorpay):  # noqa: F811
    link = await _filled(platform, admin)
    await _paid(platform, razorpay, link)
    assert await _store(session) is not None


async def test_an_owner_can_still_add_a_teammate_who_is_new_to_ecommee(closed, platform, session, make_merchant, make_brand):
    from sqlalchemy import select

    from app.notifications.models import OutboxEmail

    owner = await make_merchant("team-owner@links.example.com")
    brand = await make_brand(owner, "Team Shop", plan="PRO")
    members = f"/api/v1/brands/{brand.id}/members"
    added = await platform.post(members, json={"email": "newbie@links.example.com", "role": "ORDER_MANAGER"}, headers=owner.headers)
    assert added.status_code == 201, added.text

    mail = await session.scalar(select(OutboxEmail).where(OutboxEmail.kind == "merchant-invite"))
    assert mail.to_address == "newbie@links.example.com" and "added you to the Team Shop team" in mail.text_body
    token = mail.text_body.split("reset-password?token=")[1].split()[0]
    chosen = await platform.post("/api/v1/platform/auth/password/reset", json={"token": token, "password": "my-own-long-pw"})
    assert chosen.status_code == 200, chosen.text
    login = await platform.post("/api/v1/platform/auth/login", json={"email": "newbie@links.example.com", "password": "my-own-long-pw"})
    assert login.status_code == 200, login.text
    # The new login is a teammate's: it cannot open a store of its own.
    own = await platform.post(BRAND, json={"name": "Side Shop"}, headers={"Authorization": f"Bearer {login.json()['data']['access_token']}"})
    assert own.status_code == 403


async def test_basic_has_no_team_so_nobody_is_emailed(closed, platform, session, make_merchant, make_brand):
    from sqlalchemy import select

    from app.merchants.models import MerchantAccount

    owner = await make_merchant("solo@links.example.com")
    brand = await make_brand(owner, "Solo Shop", plan="BASIC")
    refused = await platform.post(f"/api/v1/brands/{brand.id}/members", json={"email": "nobody@links.example.com", "role": "ADMIN"}, headers=owner.headers)
    assert refused.status_code == 403
    assert await session.scalar(select(MerchantAccount).where(MerchantAccount.email == "nobody@links.example.com")) is None
