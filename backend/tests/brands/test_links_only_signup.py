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
