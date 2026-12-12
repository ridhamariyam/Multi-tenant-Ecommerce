"""The platform team sets up a store for a client; the client chooses their own
password from an emailed link and can change it later from the dashboard."""

from __future__ import annotations

import re
from urllib.parse import unquote

from sqlalchemy import select

from app.merchants.models import MerchantAccount
from app.notifications.models import OutboxEmail
from app.stores.models import Store
from tests.brands.conftest import PASSWORD

ADMIN = "/api/v1/platform/admin"
AUTH = "/api/v1/platform/auth"
NEW_PASSWORD = "the-clients-own-passphrase"

CLIENT = {
    "owner_name": "Client Owner",
    "owner_email": "Client@Shop.example",
    "owner_phone": "+919800000001",
    "store_name": "Client Shop",
    "subdomain": "clientshop",
    "description": "Men's and kids fashion.",
    "support_phone": "+919800000002",
}


async def test_an_operator_sets_up_a_client_store_and_the_client_sets_the_password(platform, session, make_merchant):
    operator = await make_merchant("ops@ecommee.example", platform_admin=True)

    response = await platform.post(f"{ADMIN}/clients", json=CLIENT, headers=operator.headers)

    assert response.status_code == 201, response.text
    body = response.json()["data"]
    assert body["existing_account"] is False
    assert body["brand"]["brand"]["name"] == "Client Shop"
    assert body["brand"]["store"]["subdomain"] == "clientshop"
    account = await session.scalar(select(MerchantAccount).where(MerchantAccount.email == "client@shop.example"))
    assert account is not None and account.name == "Client Owner"

    sent = (await session.scalars(select(OutboxEmail).where(OutboxEmail.kind == "merchant-invite"))).all()
    assert len(sent) == 1 and sent[0].to_address == "client@shop.example"
    match = re.search(r"reset-password\?token=(\S+)", sent[0].text_body)
    assert match and body["set_password_link"].endswith(match.group(1))
    token = unquote(match.group(1))

    chosen = await platform.post(f"{AUTH}/password/reset", json={"token": token, "password": NEW_PASSWORD})
    login = await platform.post(f"{AUTH}/login", json={"email": "client@shop.example", "password": NEW_PASSWORD})
    assert chosen.status_code == 200, chosen.text
    assert login.status_code == 200
    brands = await platform.get("/api/v1/brands/me", headers={"Authorization": f"Bearer {login.json()['data']['access_token']}"})
    assert [b["brand"]["name"] for b in brands.json()["data"]] == ["Client Shop"]


async def test_an_existing_account_gets_the_store_without_a_new_password_link(platform, session, make_merchant):
    operator = await make_merchant("ops@ecommee.example", platform_admin=True)
    await make_merchant("client@shop.example")

    response = await platform.post(f"{ADMIN}/clients", json=CLIENT, headers=operator.headers)

    assert response.status_code == 201, response.text
    assert response.json()["data"]["existing_account"] is True
    assert response.json()["data"]["set_password_link"] is None
    assert (await session.scalars(select(OutboxEmail).where(OutboxEmail.kind == "merchant-invite"))).all() == []


async def test_only_operators_can_set_up_client_stores_and_addresses_stay_unique(platform, session, make_merchant):
    operator = await make_merchant("ops@ecommee.example", platform_admin=True)
    someone = await make_merchant("someone@shop.example")

    refused = await platform.post(f"{ADMIN}/clients", json=CLIENT, headers=someone.headers)
    first = await platform.post(f"{ADMIN}/clients", json=CLIENT, headers=operator.headers)
    taken = await platform.post(
        f"{ADMIN}/clients", json={**CLIENT, "owner_email": "other@shop.example"}, headers=operator.headers
    )
    bad = await platform.post(f"{ADMIN}/clients", json={**CLIENT, "subdomain": "Bad.Name_1"}, headers=operator.headers)

    assert refused.status_code == 403
    assert first.status_code == 201
    assert taken.status_code == 409
    assert bad.status_code == 422
    assert len((await session.scalars(select(Store).where(Store.subdomain == "clientshop"))).all()) == 1
    other = await session.scalar(select(MerchantAccount).where(MerchantAccount.email == "other@shop.example"))
    assert other is None  # a failed setup leaves no half-made account


async def test_an_owner_changes_their_password_and_other_sessions_end(platform, make_merchant):
    await make_merchant("owner@alpha.example")
    here = (await platform.post(f"{AUTH}/login", json={"email": "owner@alpha.example", "password": PASSWORD})).json()["data"]
    elsewhere = (await platform.post(f"{AUTH}/login", json={"email": "owner@alpha.example", "password": PASSWORD})).json()["data"]
    headers = {"Authorization": f"Bearer {here['access_token']}"}

    wrong = await platform.post(
        f"{AUTH}/password/change",
        json={"current_password": "not-the-password", "new_password": NEW_PASSWORD},
        headers=headers,
    )
    short = await platform.post(
        f"{AUTH}/password/change", json={"current_password": PASSWORD, "new_password": "short"}, headers=headers
    )
    changed = await platform.post(
        f"{AUTH}/password/change",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD, "refresh_token": here["refresh_token"]},
        headers=headers,
    )

    assert wrong.status_code == 400 and short.status_code == 422
    assert changed.status_code == 200, changed.text
    old = await platform.post(f"{AUTH}/login", json={"email": "owner@alpha.example", "password": PASSWORD})
    new = await platform.post(f"{AUTH}/login", json={"email": "owner@alpha.example", "password": NEW_PASSWORD})
    assert old.status_code == 401 and new.status_code == 200
    assert (await platform.post(f"{AUTH}/refresh", json={"refresh_token": here["refresh_token"]})).status_code == 200
    assert (await platform.post(f"{AUTH}/refresh", json={"refresh_token": elsewhere["refresh_token"]})).status_code == 401
