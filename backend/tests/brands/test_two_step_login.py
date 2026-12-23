"""Two-step login for super admins: set up, turn on, sign in with a code, no replays, turn off, shell reset."""

from __future__ import annotations

import time

from sqlalchemy import select

from app.commands import platform_admin as platform_admin_command
from app.merchants import two_step
from app.subscriptions.models import PlatformAuditEvent
from tests.brands.conftest import PASSWORD

LOGIN = "/api/v1/platform/auth/login"
ME = "/api/v1/platform/auth/me"
TWO_STEP = "/api/v1/platform/auth/two-step"


def test_codes_match_the_rfc_6238_test_vector():
    # RFC 6238 appendix B, SHA1, key "12345678901234567890" (base32 below), T=59 -> 94287082 (8 digits).
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
    assert two_step.code_now(secret, at=59) == "287082"
    assert two_step.code_now(secret, at=1111111109) == "081804"
    assert two_step.matching_step(secret, "287 082", at=59) == 1
    assert two_step.matching_step(secret, "000000", at=59) is None
    assert two_step.matching_step(secret, "12345", at=59) is None


async def _turn_on(platform, admin) -> str:
    started = await platform.post(f"{TWO_STEP}/setup", headers=admin.headers)
    assert started.status_code == 200, started.text
    data = started.json()["data"]
    assert data["otpauth_uri"].startswith("otpauth://totp/Ecommee:")
    secret = data["secret"]
    # The previous step: the login check below uses the current one, and each step works once.
    enabled = await platform.post(
        f"{TWO_STEP}/enable",
        json={"code": two_step.code_now(secret, time.time() - 30)},
        headers=admin.headers,
    )
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["data"]["enabled"] is True
    return secret


async def test_a_super_admin_turns_it_on_and_then_needs_a_code_to_sign_in(
    platform, make_merchant, session
):
    admin = await make_merchant("boss@ecommee.example", platform_admin=True)
    assert (await platform.get(TWO_STEP, headers=admin.headers)).json()["data"]["enabled"] is False
    secret = await _turn_on(platform, admin)

    await session.refresh(admin.account)
    assert admin.account.totp_secret and secret not in admin.account.totp_secret  # stored encrypted

    without = await platform.post(
        LOGIN, json={"email": "boss@ecommee.example", "password": PASSWORD}
    )
    assert without.status_code == 401
    assert without.json()["error"]["code"] == "AUTH_TWO_STEP_REQUIRED"

    wrong = await platform.post(
        LOGIN, json={"email": "boss@ecommee.example", "password": PASSWORD, "code": "000000"}
    )
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "AUTH_INVALID_TWO_STEP_CODE"

    code = two_step.code_now(secret)
    right = await platform.post(
        LOGIN, json={"email": "boss@ecommee.example", "password": PASSWORD, "code": code}
    )
    assert right.status_code == 200, right.text
    me = await platform.get(
        ME, headers={"Authorization": f"Bearer {right.json()['data']['access_token']}"}
    )
    assert me.json()["data"]["two_step_enabled"] is True

    replay = await platform.post(
        LOGIN, json={"email": "boss@ecommee.example", "password": PASSWORD, "code": code}
    )
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "AUTH_INVALID_TWO_STEP_CODE"

    events = (
        await session.scalars(
            select(PlatformAuditEvent.action).where(
                PlatformAuditEvent.actor_email == "boss@ecommee.example"
            )
        )
    ).all()
    assert "two_step.enabled" in events


async def test_a_wrong_password_never_reveals_that_a_code_is_needed(platform, make_merchant):
    admin = await make_merchant("boss2@ecommee.example", platform_admin=True)
    await _turn_on(platform, admin)
    response = await platform.post(
        LOGIN, json={"email": "boss2@ecommee.example", "password": "wrong-password"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_INVALID_CREDENTIALS"


async def test_it_stays_off_until_a_first_code_confirms_it(platform, make_merchant):
    admin = await make_merchant("boss3@ecommee.example", platform_admin=True)
    assert (await platform.post(f"{TWO_STEP}/setup", headers=admin.headers)).status_code == 200
    bad = await platform.post(f"{TWO_STEP}/enable", json={"code": "000000"}, headers=admin.headers)
    assert bad.status_code == 400
    login = await platform.post(
        LOGIN, json={"email": "boss3@ecommee.example", "password": PASSWORD}
    )
    assert login.status_code == 200, login.text


async def test_setting_up_again_while_on_is_refused(platform, make_merchant):
    admin = await make_merchant("boss4@ecommee.example", platform_admin=True)
    await _turn_on(platform, admin)
    again = await platform.post(f"{TWO_STEP}/setup", headers=admin.headers)
    assert again.status_code == 409


async def test_turning_off_needs_the_password_and_a_code(platform, make_merchant):
    admin = await make_merchant("boss5@ecommee.example", platform_admin=True)
    secret = await _turn_on(platform, admin)
    no_password = await platform.post(
        f"{TWO_STEP}/disable",
        json={"password": "wrong-password", "code": two_step.code_now(secret)},
        headers=admin.headers,
    )
    assert no_password.status_code == 401
    off = await platform.post(
        f"{TWO_STEP}/disable",
        json={"password": PASSWORD, "code": two_step.code_now(secret)},
        headers=admin.headers,
    )
    assert off.status_code == 200, off.text
    assert off.json()["data"]["enabled"] is False
    login = await platform.post(
        LOGIN, json={"email": "boss5@ecommee.example", "password": PASSWORD}
    )
    assert login.status_code == 200


async def test_only_super_admins_can_set_it_up(platform, make_merchant):
    owner = await make_merchant("shop-owner@brands.example.com")
    response = await platform.post(f"{TWO_STEP}/setup", headers=owner.headers)
    assert response.status_code == 403


async def test_the_shell_command_resets_a_lost_phone(platform, make_merchant, session, monkeypatch):
    admin = await make_merchant("boss6@ecommee.example", platform_admin=True)
    await _turn_on(platform, admin)

    class _Session:
        async def __aenter__(self):
            return session

        async def __aexit__(self, *exc):
            return False

    monkeypatch.setattr(platform_admin_command, "AsyncSessionLocal", _Session)
    assert await platform_admin_command.run("reset-two-step", "boss6@ecommee.example") == 0
    login = await platform.post(
        LOGIN, json={"email": "boss6@ecommee.example", "password": PASSWORD}
    )
    assert login.status_code == 200, login.text


# ----------------------------------------------------- mandatory for super admins (launch audit, Dec 2026)


async def test_a_super_admin_without_two_step_can_only_set_it_up(platform, make_merchant, session, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "platform_admin_two_step_required", True)
    admin = await make_merchant("enrol@ecommee.example", platform_admin=True)

    blocked = await platform.get("/api/v1/platform/admin/plans", headers=admin.headers)
    status = await platform.get(TWO_STEP, headers=admin.headers)
    secret = await _turn_on(platform, admin)
    allowed = await platform.get("/api/v1/platform/admin/plans", headers=admin.headers)
    off = await platform.post(
        f"{TWO_STEP}/disable", json={"password": PASSWORD, "code": two_step.code_now(secret)}, headers=admin.headers
    )

    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "TWO_STEP_SETUP_REQUIRED"
    assert status.status_code == 200 and status.json()["data"] == {"enabled": False, "enabled_at": None, "required": True, "available": True}
    assert allowed.status_code == 200, allowed.text
    assert off.status_code == 409  # cannot be switched off while required; the shell reset is the recovery
    await session.refresh(admin.account)
    assert admin.account.two_step_enabled


async def test_a_merchant_who_is_not_a_super_admin_is_unaffected(platform, make_merchant, make_brand, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "platform_admin_two_step_required", True)
    brand = await make_brand(await make_merchant("plain-owner@ecommee.example"), "Plain Owner")

    assert (await platform.get("/api/v1/brand/billing", headers=brand.headers)).status_code == 200
    assert (await platform.get(TWO_STEP, headers=brand.headers)).status_code in (401, 403)


async def test_with_the_login_code_off_a_password_is_enough(platform, make_merchant, monkeypatch):
    from app.core.config import get_settings

    admin = await make_merchant("nocode@ecommee.example", platform_admin=True)
    await _turn_on(platform, admin)
    login = {"email": "nocode@ecommee.example", "password": PASSWORD}
    asked = await platform.post(LOGIN, json=login)
    monkeypatch.setattr(get_settings(), "platform_admin_two_step_required", True)
    monkeypatch.setattr(get_settings(), "platform_admin_login_code", False)

    signed_in = await platform.post(LOGIN, json=login)
    wrong = await platform.post(LOGIN, json={**login, "password": "not-the-password"})
    fresh = await make_merchant("nocode2@ecommee.example", platform_admin=True)
    console = await platform.get("/api/v1/platform/admin/plans", headers=fresh.headers)
    status = await platform.get(TWO_STEP, headers=fresh.headers)

    assert asked.status_code == 401
    assert signed_in.status_code == 200, signed_in.text
    assert wrong.status_code == 401
    assert console.status_code == 200, console.text
    assert status.json()["data"]["required"] is False and status.json()["data"]["available"] is False
