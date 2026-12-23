"""Store admins and staff log in on the shared dashboard, whose address belongs to no store."""

from __future__ import annotations

import pytest
from sqlalchemy import update

from app.users.models import User
from tests.brands.test_store import at

pytestmark = pytest.mark.asyncio(loop_scope="session")
API, PASSWORD = "/api/v1", "Helper-Pass-2026!"


@pytest.fixture
async def stores(make_merchant, make_brand):
    one = await make_brand(await make_merchant("one@shared.example.com"), "Shared One")
    two = await make_brand(await make_merchant("two@shared.example.com"), "Shared Two")
    return one, two


async def add(platform, brand, email="helper@shared.example.com", password=PASSWORD, phone="9876500001", **extra):
    body = {"name": "Helper", "email": email, "phone": phone, "password": password, "role": "STAFF", "permissions": ["orders.view"], **extra}
    response = await platform.post(f"{API}/admin/staff", json=body, headers=brand.headers)
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def log_in(platform, identifier="helper@shared.example.com", password=PASSWORD, role="staff", **kw):
    return await platform.post(f"{API}/{role}/auth/login", json={"identifier": identifier, "password": password}, **kw)


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


async def test_staff_log_in_and_reach_only_their_own_store(platform, stores):
    one, two = stores
    await add(platform, one)
    for identifier in ("helper@shared.example.com", " Helper@Shared.example.com ", "9876500001"):
        response = await log_in(platform, identifier)
        assert response.status_code == 200, response.text
    tokens = response.json()["data"]

    me = await platform.get(f"{API}/auth/me", headers=bearer(tokens["access_token"]))
    assert me.status_code == 200 and me.json()["data"]["email"] == "helper@shared.example.com"
    assert (await platform.get(f"{API}/admin/orders", headers=bearer(tokens["access_token"]))).status_code == 200
    # Their permissions still count, and at another store's address the login is nothing.
    assert (await platform.get(f"{API}/admin/staff", headers=bearer(tokens["access_token"]))).status_code == 403
    other = await platform.get(f"{API}/admin/orders", headers={**bearer(tokens["access_token"]), **at(f"{two.subdomain}.localhost")})
    assert other.status_code in (401, 404)

    again = await platform.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert again.status_code == 200, again.text
    fresh = again.json()["data"]
    assert (await platform.get(f"{API}/admin/orders", headers=bearer(fresh["access_token"]))).status_code == 200
    assert (await platform.post(f"{API}/auth/logout", json={"refresh_token": fresh["refresh_token"]})).status_code == 204


async def test_wrong_logins_all_get_the_same_answer(platform, session, stores):
    one, _ = stores
    helper = await add(platform, one)
    answers = [await log_in(platform, password="not-it-at-all"), await log_in(platform, "nobody@shared.example.com"),
               await log_in(platform, "not a phone"), await log_in(platform, role="admin"), await log_in(platform, "one@shared.example.com")]  # fmt: skip
    assert {(r.status_code, r.json()["message"]) for r in answers} == {(401, "Invalid credentials")}

    tokens = (await log_in(platform)).json()["data"]
    await session.execute(update(User).where(User.id == helper["id"]).values(status="INACTIVE"))
    await session.commit()
    assert (await log_in(platform)).status_code == 401
    assert (await platform.get(f"{API}/admin/orders", headers=bearer(tokens["access_token"]))).status_code == 401
    assert (await platform.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})).status_code == 401


async def test_the_password_picks_the_store_when_someone_works_for_two(platform, stores):
    one, two = stores
    await add(platform, one)
    await add(platform, two, password="Other-Pass-2026!")
    first, second = (await log_in(platform)).json()["data"], (await log_in(platform, password="Other-Pass-2026!")).json()["data"]
    seen = [(await platform.get(f"{API}/auth/me", headers=bearer(t["access_token"]))).json()["data"]["id"] for t in (first, second)]
    assert seen[0] != seen[1]


async def test_the_same_password_in_two_stores_is_never_guessed(platform, stores):
    one, two = stores
    await add(platform, one)
    await add(platform, two)
    response = await log_in(platform)
    assert response.status_code == 401 and "more than one store" in response.json()["message"]


async def test_a_wrong_password_is_limited(platform, stores):
    from app.core.config import get_settings

    await add(platform, stores[0], email="limited@shared.example.com")
    codes = [(await log_in(platform, "limited@shared.example.com", password="guess-guess")).status_code for _ in range(get_settings().login_rate_limit_attempts + 1)]
    assert codes[-1] == 429 and set(codes[:-1]) == {401}


async def test_a_shoppers_token_names_no_store_there(platform, session, stores):
    from app.auth.security import create_access_token, create_refresh_token
    from app.users.repository import UserRepository

    shopper = await UserRepository(session).create(tenant_id=stores[0].id, phone="+919876512345", role="CUSTOMER", is_verified=True)
    await session.commit()
    token = create_access_token(user_id=shopper.id, tenant_id=stores[0].id, role="CUSTOMER")
    assert (await platform.get(f"{API}/auth/me", headers=bearer(token))).status_code == 404
    refresh = create_refresh_token(user_id=shopper.id, tenant_id=stores[0].id)
    assert (await platform.post(f"{API}/auth/refresh", json={"refresh_token": refresh})).status_code == 401
