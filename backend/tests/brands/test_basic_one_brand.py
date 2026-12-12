"""Basic includes one store: a Basic owner cannot register another brand themselves."""

from __future__ import annotations

REGISTER = "/api/v1/brands/register"
MINE = "/api/v1/brands/me"
CLIENTS = "/api/v1/platform/admin/clients"


async def test_a_basic_owner_cannot_register_a_second_brand(platform, make_merchant, make_brand):
    owner = await make_merchant("basic-one@brands.example.com")
    await make_brand(owner, "Basic One", plan="TRIAL")
    response = await platform.post(REGISTER, json={"name": "Basic Two"}, headers=owner.headers)
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "BRAND_ONE_ON_BASIC"


async def test_a_pro_owner_can_register_another_brand(platform, make_merchant, make_brand):
    owner = await make_merchant("pro-many@brands.example.com")
    await make_brand(owner, "Pro One", plan="PRO")
    response = await platform.post(REGISTER, json={"name": "Pro Two"}, headers=owner.headers)
    assert response.status_code == 201, response.text


async def test_an_owner_with_a_pro_and_a_basic_brand_is_refused(platform, make_merchant, make_brand):
    owner = await make_merchant("mixed@brands.example.com")
    await make_brand(owner, "Mixed Pro", plan="PRO")
    await make_brand(owner, "Mixed Basic", plan="TRIAL")
    response = await platform.post(REGISTER, json={"name": "Mixed Third"}, headers=owner.headers)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "BRAND_ONE_ON_BASIC"


async def test_brands_me_says_which_brands_are_basic(platform, make_merchant, make_brand):
    owner = await make_merchant("which@brands.example.com")
    await make_brand(owner, "Which Pro", plan="PRO")
    await make_brand(owner, "Which Basic", plan="TRIAL")
    rows = (await platform.get(MINE, headers=owner.headers)).json()["data"]
    assert {r["brand"]["name"]: r["basic"] for r in rows} == {"Which Pro": False, "Which Basic": True}


async def test_the_platform_team_can_still_set_up_a_client_store_for_a_basic_owner(platform, make_merchant, make_brand):
    operator = await make_merchant("ops-basic@ecommee.example", platform_admin=True)
    owner = await make_merchant("client-basic@brands.example.com")
    await make_brand(owner, "Client First", plan="TRIAL")
    response = await platform.post(
        CLIENTS,
        json={"owner_name": "Client", "owner_email": "client-basic@brands.example.com", "store_name": "Client Second", "subdomain": "clientsecond"},
        headers=operator.headers,
    )
    assert response.status_code == 201, response.text
