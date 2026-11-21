"""Shoppers' email + password accounts: one per brand, verified by link, reset by link."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.auth.models import CustomerAuthToken, RefreshToken
from app.core.config import get_settings
from app.notifications.models import OutboxEmail
from app.orders.models import Order
from app.users.models import User
from tests.orders.conftest import CART, CHECKOUT, ORDERS, address_payload

AUTH = "/api/v1/auth/email"
PASSWORD = "Sunny-Mango-42"


async def _signup(client, address="meera@shopper.example", password=PASSWORD, name="Meera"):
    return await client.post(f"{AUTH}/signup", json={"email": address, "password": password, "name": name})


async def _link(session, kind: str, to: str) -> str:
    """The token from the newest outbox email of `kind` to `to` (as the shopper would click it)."""
    mail = await session.scalar(
        select(OutboxEmail).where(OutboxEmail.kind == kind, OutboxEmail.to_address == to).order_by(OutboxEmail.created_at.desc())
    )
    assert mail is not None, f"no {kind} email to {to}"
    return re.search(r"token=([\w\-%]+)", mail.text_body).group(1)


def bearer(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def test_sign_up_signs_in_at_once_and_emails_a_verification_link(client, session, tenant):
    response = await _signup(client)

    assert response.status_code == 201, response.text
    tokens = response.json()["data"]
    me = (await client.get("/api/v1/auth/me", headers=bearer(tokens))).json()["data"]
    assert me["email"] == "meera@shopper.example"
    user = await session.scalar(select(User).where(User.tenant_id == tenant.id, User.email == "meera@shopper.example"))
    assert user.email_verified_at is None and user.password_hash.startswith("$")  # hashed, never stored plain
    mail = await session.scalar(select(OutboxEmail).where(OutboxEmail.kind == "customer-verify-email"))
    assert mail.to_address == "meera@shopper.example" and "/verify-email?token=" in mail.text_body
    assert mail.tenant_id == tenant.id and mail.from_name  # sent in the brand's name


async def test_the_same_email_twice_at_one_brand_is_refused(client, tenant):
    assert (await _signup(client)).status_code == 201

    again = await _signup(client, "MEERA@shopper.example")

    assert again.status_code == 409 and again.json()["error"]["code"] == "AUTH_EMAIL_TAKEN"


async def test_the_same_person_can_have_accounts_at_two_brands(client, other_client, tenant, other_tenant):
    assert (await _signup(client)).status_code == 201
    assert (await _signup(other_client)).status_code == 201


@pytest.mark.parametrize(("password", "why"), [("short7!", "8 characters"), ("password123", "too common"), ("12345678", "too common")])
async def test_weak_passwords_are_refused(client, tenant, password, why):
    response = await _signup(client, password=password)

    assert response.status_code == 400 and why in response.json()["message"].lower()


async def test_login_and_a_wrong_password_or_unknown_email_look_the_same(client, tenant):
    await _signup(client)

    good = await client.post(f"{AUTH}/login", json={"email": "meera@shopper.example", "password": PASSWORD})
    wrong = await client.post(f"{AUTH}/login", json={"email": "meera@shopper.example", "password": "Wrong-Mango-42"})
    nobody = await client.post(f"{AUTH}/login", json={"email": "nobody@shopper.example", "password": PASSWORD})

    assert good.status_code == 200 and good.json()["data"]["access_token"]
    assert wrong.status_code == nobody.status_code == 401
    assert wrong.json()["error"]["code"] == nobody.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"
    assert wrong.json()["message"] == nobody.json()["message"]


async def test_verification_works_once_and_not_after_24_hours(client, session, tenant):
    await _signup(client)
    token = await _link(session, "customer-verify-email", "meera@shopper.example")

    first = await client.post(f"{AUTH}/verify", json={"token": token})
    reused = await client.post(f"{AUTH}/verify", json={"token": token})

    assert first.status_code == 200 and first.json()["data"]["verified"] is True
    assert reused.status_code == 400 and reused.json()["error"]["code"] == "AUTH_INVALID_LINK"
    user = await session.scalar(select(User).where(User.email == "meera@shopper.example"))
    await session.refresh(user)
    assert user.email_verified_at is not None

    await _signup(client, "late@shopper.example")
    late = await _link(session, "customer-verify-email", "late@shopper.example")
    row = await session.scalar(select(CustomerAuthToken).join(User, User.id == CustomerAuthToken.user_id).where(User.email == "late@shopper.example"))
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    await session.commit()
    expired = await client.post(f"{AUTH}/verify", json={"token": late})
    assert expired.status_code == 400 and expired.json()["error"]["code"] == "AUTH_INVALID_LINK"


async def test_a_reset_link_works_once_expires_and_signs_out_everywhere(client, session, tenant):
    tokens = (await _signup(client)).json()["data"]
    other_session = (await client.post(f"{AUTH}/login", json={"email": "meera@shopper.example", "password": PASSWORD})).json()["data"]

    forgot = await client.post(f"{AUTH}/password/forgot", json={"email": "meera@shopper.example"})
    token = await _link(session, "customer-password-reset", "meera@shopper.example")
    reset = await client.post(f"{AUTH}/password/reset", json={"token": token, "password": "Fresh-Guava-77"})
    reused = await client.post(f"{AUTH}/password/reset", json={"token": token, "password": "Another-Guava-77"})

    assert forgot.status_code == 200 and reset.status_code == 200, reset.text
    assert reused.status_code == 400 and reused.json()["error"]["code"] == "AUTH_INVALID_LINK"
    # Every session ended: neither refresh token works any more.
    for pair in (tokens, other_session):
        refreshed = await client.post("/api/v1/auth/refresh", json={"refresh_token": pair["refresh_token"]})
        assert refreshed.status_code == 401
    live = (await session.scalars(select(RefreshToken).where(RefreshToken.revoked_at.is_(None)))).all()
    assert live == []
    assert (await client.post(f"{AUTH}/login", json={"email": "meera@shopper.example", "password": PASSWORD})).status_code == 401
    assert (await client.post(f"{AUTH}/login", json={"email": "meera@shopper.example", "password": "Fresh-Guava-77"})).status_code == 200

    await client.post(f"{AUTH}/password/forgot", json={"email": "meera@shopper.example"})
    later = await _link(session, "customer-password-reset", "meera@shopper.example")
    row = await session.scalar(select(CustomerAuthToken).where(CustomerAuthToken.purpose == "RESET_PASSWORD", CustomerAuthToken.used_at.is_(None)))
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    await session.commit()
    expired = await client.post(f"{AUTH}/password/reset", json={"token": later, "password": "Late-Guava-77"})
    assert expired.status_code == 400


async def test_asking_for_a_reset_never_reveals_whether_an_account_exists(client, session, tenant):
    await _signup(client)

    known = await client.post(f"{AUTH}/password/forgot", json={"email": "meera@shopper.example"})
    unknown = await client.post(f"{AUTH}/password/forgot", json={"email": "nobody@shopper.example"})

    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    sent = (await session.scalars(select(OutboxEmail.to_address).where(OutboxEmail.kind == "customer-password-reset"))).all()
    assert sent == ["meera@shopper.example"]


async def test_sign_in_is_rate_limited_per_brand_ip_and_email(client, tenant):
    await _signup(client)
    limit = get_settings().login_rate_limit_attempts

    responses = [
        await client.post(f"{AUTH}/login", json={"email": "meera@shopper.example", "password": "Nope-Nope-123"})
        for _ in range(limit + 1)
    ]

    assert [r.status_code for r in responses[:limit]] == [401] * limit
    assert responses[-1].status_code == 429


async def test_sign_up_and_reset_requests_are_rate_limited_too(client, tenant):
    limit = get_settings().login_rate_limit_attempts
    signups = [await _signup(client, "spam@shopper.example", password="weak") for _ in range(limit + 1)]
    resets = [await client.post(f"{AUTH}/password/forgot", json={"email": "victim@shopper.example"}) for _ in range(limit + 1)]

    assert signups[-1].status_code == 429
    assert resets[-1].status_code == 429


async def test_guest_orders_with_the_email_join_the_account_only_after_verification(client, session, tenant, variant):
    cart = (await client.post(f"{CART}/guest")).json()["data"]
    headers = {"X-Cart-Token": cart["guest_token"]}
    await client.post(f"{CART}/items", json={"variant_id": variant["id"], "quantity": 1}, headers=headers)
    contact = {"name": "Meera", "phone": "9822220001", "email": "Meera@Shopper.example"}
    placed = await client.post(f"{CHECKOUT}/guest", json={"contact": contact, "address": address_payload()}, headers=headers)
    assert placed.status_code == 201, placed.text
    order_number = placed.json()["data"]["order_number"]

    tokens = (await _signup(client)).json()["data"]
    before = (await client.get(ORDERS, headers=bearer(tokens))).json()["data"]
    verified = await client.post(f"{AUTH}/verify", json={"token": await _link(session, "customer-verify-email", "meera@shopper.example")})
    after = (await client.get(ORDERS, headers=bearer(tokens))).json()["data"]

    assert before == []  # unverified: the guest order stays hidden
    assert verified.json()["data"]["linked_orders"] == 1
    assert [o["order_number"] for o in after] == [order_number]
    order = await session.scalar(select(Order).where(Order.order_number == order_number))
    assert order.is_guest is True  # still marked as placed by a guest


async def test_another_brands_guest_order_is_never_linked(client, other_client, session, tenant, other_tenant, variant):
    cart = (await client.post(f"{CART}/guest")).json()["data"]
    headers = {"X-Cart-Token": cart["guest_token"]}
    await client.post(f"{CART}/items", json={"variant_id": variant["id"], "quantity": 1}, headers=headers)
    contact = {"name": "Meera", "phone": "9822220002", "email": "meera@shopper.example"}
    assert (await client.post(f"{CHECKOUT}/guest", json={"contact": contact, "address": address_payload()}, headers=headers)).status_code == 201

    await _signup(other_client)
    mail = await session.scalar(select(OutboxEmail).where(OutboxEmail.kind == "customer-verify-email", OutboxEmail.tenant_id == other_tenant.id))
    token = re.search(r"token=([\w\-%]+)", mail.text_body).group(1)
    verified = await other_client.post(f"{AUTH}/verify", json={"token": token})

    assert verified.json()["data"]["linked_orders"] == 0


async def test_a_customer_token_is_refused_on_another_brands_domain(client, other_client, tenant, other_tenant):
    tokens = (await _signup(client)).json()["data"]

    mine = await client.get("/api/v1/auth/me", headers=bearer(tokens))
    elsewhere = await other_client.get("/api/v1/auth/me", headers=bearer(tokens))
    verify_elsewhere = await other_client.post(f"{AUTH}/login", json={"email": "meera@shopper.example", "password": PASSWORD})

    assert mine.status_code == 200
    assert elsewhere.status_code == 401
    assert verify_elsewhere.status_code == 401  # the account belongs to one brand only


async def test_a_link_from_one_brand_does_not_work_at_another(client, other_client, session, tenant, other_tenant):
    await _signup(client)
    token = await _link(session, "customer-verify-email", "meera@shopper.example")

    response = await other_client.post(f"{AUTH}/verify", json={"token": token})

    assert response.status_code == 400


async def test_google_sign_in_still_works(client, monkeypatch, tenant):
    claims = {"iss": "accounts.google.com", "sub": "g-1", "email": "gina@gmail.example", "email_verified": True, "name": "Gina"}

    async def fake_verify(credential):
        assert credential == "google-id-token"
        return claims

    monkeypatch.setattr("app.auth.service.verify_google_credential", fake_verify)
    response = await client.post("/api/v1/auth/google/login", json={"credential": "google-id-token"})

    assert response.status_code == 200 and response.json()["data"]["access_token"]


async def test_the_google_stand_in_is_for_development_only(client, monkeypatch, tenant):
    settings = get_settings()
    monkeypatch.setattr(settings, "google_auth_mock", True)
    stand_in = await client.post("/api/v1/auth/google/login", json={"credential": "mock:tester@shopper.example:Tess"})
    assert stand_in.status_code == 200, stand_in.text

    from pydantic import ValidationError

    from app.core.config import Settings
    from tests.core.test_provisioning import STRONG_SECRETS
    from tests.core.test_smtp_settings import GMAIL

    production = {"_env_file": None, "environment": "production", **STRONG_SECRETS, **GMAIL}
    assert Settings(**production).google_auth_mock is False  # the same settings, no stand-in: fine
    with pytest.raises(ValidationError, match="GOOGLE_AUTH_MOCK"):
        Settings(**production, google_auth_mock=True)
    with pytest.raises(ValidationError, match="OTP_PROVIDER=mock"):
        Settings(**production, otp_provider="mock")


async def test_the_store_lists_only_the_sign_in_methods_its_plan_allows(client, tenant):
    methods = (await client.get("/api/v1/storefront/auth-methods")).json()["data"]

    assert methods["guest_checkout"] is True and methods["email_password"] is True
