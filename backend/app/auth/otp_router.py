"""Phone OTP sign-in (Growth and above), sent by the server so each SMS is metered.

send: the plan must include phone OTP; one message unit is reserved from the
month's allowance (then packs) before MSG91 is called, and given back if the
send fails. With nothing left the API answers QUOTA_EXHAUSTED and nothing is
sent. verify: MSG91 checks the code; the number is then signed in (or
registered). Google, email and guest checkout keep working either way.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.otp import get_otp_provider
from app.auth.phone import normalize_phone
from app.auth.schemas import TokenPair
from app.auth.service import AuthService
from app.core import rate_limit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.error_codes import AuthErrorCode
from app.core.exceptions import AuthenticationError, ServiceUnavailableError, ValidationError
from app.core.request_context import client_ip
from app.core.responses import ApiResponse, ok
from app.subscriptions import metering
from app.subscriptions.constants import Feature
from app.subscriptions.entitlements import require_feature
from app.tenants.models import Tenant
from app.tenants.resolver import CurrentTenant

router = APIRouter(prefix="/auth/otp", tags=["Auth"])


class SendPayload(BaseModel):
    phone: str = Field(min_length=6, max_length=20)


class VerifyPayload(BaseModel):
    phone: str = Field(min_length=6, max_length=20)
    code: str = Field(min_length=4, max_length=8, pattern=r"^\d+$")


def _phone(raw: str) -> str:
    try:
        return normalize_phone(raw)
    except ValueError as exc:
        raise ValidationError("Enter a valid mobile number.", details=[{"field": "phone", "message": "Invalid phone"}]) from exc


async def _throttle(request: Request, tenant: Tenant, scope: str, phone: str, limit: int) -> str:
    settings = get_settings()
    ip = client_ip(request)
    window = settings.otp_rate_limit_window_seconds
    await rate_limit.hit(rate_limit.key_for(f"{scope}-ip", str(tenant.id), ip), limit=settings.otp_ip_rate_limit_attempts, window_seconds=window)
    key = rate_limit.key_for(scope, str(tenant.id), ip, phone)
    await rate_limit.hit(key, limit=limit, window_seconds=window)
    return key


@router.post("/send", response_model=ApiResponse[None], summary="Text a sign-in code to a phone (metered)")
async def send_code(request: Request, data: SendPayload, tenant: CurrentTenant, session: AsyncSession = Depends(get_db)):
    await require_feature(session, tenant.id, Feature.PHONE_OTP)
    await require_feature(session, tenant.id, Feature.CUSTOMER_ACCOUNTS)
    phone = _phone(data.phone)
    await _throttle(request, tenant, "otp-send", phone, get_settings().otp_verify_rate_limit_attempts)
    provider = get_otp_provider()
    if provider is None:
        raise ServiceUnavailableError("Phone sign-in is not available right now.", error_code=AuthErrorCode.OTP_PROVIDER_UNAVAILABLE)
    reservation = await metering.reserve(session, tenant.id, "message")  # QUOTA_EXHAUSTED: nothing is sent
    try:
        await provider.send(phone)
    except Exception:
        await metering.release(session, reservation)
        raise
    from app.notifications.platform_emails import quota_warnings

    await quota_warnings(session, tenant.id, "message")
    return ok(None, message="Code sent")


@router.post("/verify", response_model=ApiResponse[TokenPair], summary="Sign in with the texted code")
async def verify_code(request: Request, data: VerifyPayload, tenant: CurrentTenant, session: AsyncSession = Depends(get_db)):
    await require_feature(session, tenant.id, Feature.PHONE_OTP)
    await require_feature(session, tenant.id, Feature.CUSTOMER_ACCOUNTS)
    phone = _phone(data.phone)
    key = await _throttle(request, tenant, "otp-verify", phone, get_settings().otp_verify_rate_limit_attempts)
    provider = get_otp_provider()
    if provider is None:
        raise ServiceUnavailableError("Phone sign-in is not available right now.", error_code=AuthErrorCode.OTP_PROVIDER_UNAVAILABLE)
    if not await provider.verify(phone, data.code):
        raise AuthenticationError("That code is not right, or it has expired.", error_code=AuthErrorCode.INVALID_OTP)
    tokens = await AuthService(session, tenant).login_with_verified_phone(phone)
    await rate_limit.reset(key)
    return ok(tokens, message="Login successful")
