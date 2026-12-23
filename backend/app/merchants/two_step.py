"""Two-step login for super admins: a 6-digit code from an authenticator app.

Codes are standard time-based one-time passwords (RFC 6238: HMAC-SHA1,
6 digits, 30-second steps), so Google Authenticator, Microsoft Authenticator,
1Password and the like all work. A code is accepted one step either side of
now (phone clocks drift) and only once: the step it matched is stored and
older or equal steps are refused, so a code seen over a shoulder can't be
replayed.

Turning it on is two calls: setup stores a new secret (encrypted, pending)
and returns it for the app; enable checks a first code against it and only
then makes it required at login. A lost phone is fixed from the server shell
(python -m app.commands.platform_admin reset-two-step EMAIL), never from the
web, so a stolen password alone can't switch it off.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import verify_password
from app.core import secret_box
from app.core.database import get_db
from app.core.error_codes import AuthErrorCode
from app.core.exceptions import AuthenticationError, ConflictError, ValidationError
from app.core.responses import ApiResponse, ok
from app.merchants.dependencies import PlatformAdminAccount, login_code_on, two_step_required
from app.merchants.models import MerchantAccount

STEP_SECONDS = 30
DIGITS = 6
DRIFT_STEPS = 1
ISSUER = "Ecommee"


def new_secret() -> str:
    """A random 160-bit secret, base32 as authenticator apps expect."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _code_at(secret: str, step: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(number % 10**DIGITS).zfill(DIGITS)


def code_now(secret: str, at: float | None = None) -> str:
    return _code_at(secret, int((time.time() if at is None else at) // STEP_SECONDS))


def matching_step(secret: str, code: str, at: float | None = None) -> int | None:
    """The time step this code belongs to (within the allowed drift), or None."""
    code = "".join(ch for ch in code if ch.isdigit())
    if len(code) != DIGITS:
        return None
    now = int((time.time() if at is None else at) // STEP_SECONDS)
    found = None
    for step in range(now - DRIFT_STEPS, now + DRIFT_STEPS + 1):
        if hmac.compare_digest(_code_at(secret, step), code):
            found = step
    return found


def _secret_of(account: MerchantAccount) -> str | None:
    return secret_box.decrypt(account.totp_secret) if account.totp_secret else None


def accept_code(account: MerchantAccount, code: str, at: float | None = None) -> bool:
    """Check a code against the account's secret. A code that passes can't be used again.

    The caller commits.
    """
    secret = _secret_of(account)
    if secret is None:
        return False
    step = matching_step(secret, code, at)
    if step is None or (account.totp_last_step is not None and step <= account.totp_last_step):
        return False
    account.totp_last_step = step
    return True


def setup_uri(secret: str, email: str) -> str:
    label = f"{quote(ISSUER)}:{quote(email)}"
    return f"otpauth://totp/{label}?secret={secret}&issuer={ISSUER}&algorithm=SHA1&digits={DIGITS}&period={STEP_SECONDS}"


# ---------------------------------------------------------------- API

router = APIRouter(prefix="/platform/auth/two-step", tags=["Platform Auth"])


class TwoStepStatus(BaseModel):
    enabled: bool
    enabled_at: datetime | None
    # Super admins must have it on to use the console (and cannot turn it off there).
    required: bool = False
    # False: no code is asked at sign-in, whatever this account has set up.
    available: bool = True


class TwoStepSetup(BaseModel):
    secret: str
    otpauth_uri: str


class TwoStepCode(BaseModel):
    code: str = Field(min_length=6, max_length=12)


class TwoStepOff(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=6, max_length=12)


def _status(account: MerchantAccount) -> TwoStepStatus:
    return TwoStepStatus(
        enabled=account.two_step_enabled, enabled_at=account.totp_enabled_at, required=two_step_required(),
        available=login_code_on(),
    )


async def _throttle(request: Request, account: MerchantAccount) -> None:
    from app.merchants.router import _throttle as throttle

    await throttle(request, "two-step", str(account.id))


async def _event(
    session: AsyncSession, account: MerchantAccount, action: str, summary: str, request: Request
) -> None:
    from app.subscriptions.audit import record_platform_event

    await record_platform_event(
        session,
        account.email,
        action,
        "merchant_account",
        str(account.id),
        summary,
        request=request,
    )


@router.get("", response_model=ApiResponse[TwoStepStatus], summary="Is two-step login on for me?")
async def status(account: PlatformAdminAccount) -> ApiResponse[TwoStepStatus]:
    return ok(_status(account), message="Two-step login")


@router.post(
    "/setup",
    response_model=ApiResponse[TwoStepSetup],
    summary="Start turning on two-step login: a new secret for the app",
)
async def setup(
    account: PlatformAdminAccount, session: AsyncSession = Depends(get_db)
) -> ApiResponse[TwoStepSetup]:
    if account.two_step_enabled:
        raise ConflictError("Two-step login is already on.")
    secret = new_secret()
    account.totp_secret = secret_box.encrypt(secret)
    account.totp_last_step = None
    await session.commit()
    return ok(
        TwoStepSetup(secret=secret, otpauth_uri=setup_uri(secret, account.email)),
        message="Add this key to your authenticator app",
    )


@router.post(
    "/enable",
    response_model=ApiResponse[TwoStepStatus],
    summary="Turn on two-step login with a first code from the app",
)
async def enable(
    data: TwoStepCode,
    request: Request,
    account: PlatformAdminAccount,
    session: AsyncSession = Depends(get_db),
) -> ApiResponse[TwoStepStatus]:
    if account.two_step_enabled:
        raise ConflictError("Two-step login is already on.")
    if not account.totp_secret:
        raise ValidationError("Start the set-up first.")
    await _throttle(request, account)
    if not accept_code(account, data.code):
        raise ValidationError(
            "That code is not right. Check the app shows Ecommee and try the newest code.",
            error_code=AuthErrorCode.INVALID_TWO_STEP_CODE,
        )
    account.totp_enabled_at = datetime.now(timezone.utc)
    await _event(session, account, "two_step.enabled", "Two-step login turned on", request)
    await session.commit()
    return ok(_status(account), message="Two-step login is on")


@router.post(
    "/disable",
    response_model=ApiResponse[TwoStepStatus],
    summary="Turn off two-step login (password and a current code)",
)
async def disable(
    data: TwoStepOff,
    request: Request,
    account: PlatformAdminAccount,
    session: AsyncSession = Depends(get_db),
) -> ApiResponse[TwoStepStatus]:
    if not account.two_step_enabled:
        return ok(_status(account), message="Two-step login is off")
    if two_step_required():
        # Mandatory for super admins; a lost phone is reset from the server shell instead.
        raise ConflictError(
            "Two-step login is required for super admins. To move it to a new phone, ask for a reset "
            "(python -m app.commands.platform_admin reset-two-step), then set it up again.",
        )
    await _throttle(request, account)
    if not await verify_password(data.password, account.password_hash):
        raise AuthenticationError("Wrong password.", error_code=AuthErrorCode.INVALID_CREDENTIALS)
    if not accept_code(account, data.code):
        raise ValidationError(
            "That code is not right.", error_code=AuthErrorCode.INVALID_TWO_STEP_CODE
        )
    account.totp_secret, account.totp_enabled_at, account.totp_last_step = None, None, None
    await _event(session, account, "two_step.disabled", "Two-step login turned off", request)
    await session.commit()
    return ok(_status(account), message="Two-step login is off")
