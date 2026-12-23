from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import flags, rate_limit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.error_codes import MerchantErrorCode
from app.core.exceptions import PermissionDeniedError
from app.core.request_context import client_ip
from app.core.responses import ApiResponse, ok
from app.merchants.dependencies import CurrentAccount
from app.merchants.schemas import (
    MerchantAccountRead,
    MerchantLogin,
    MerchantProfileUpdate,
    MerchantRefresh,
    MerchantRegister,
    MerchantSession,
)
from app.merchants.constants import MIN_PASSWORD_LENGTH
from app.merchants.service import MerchantAuthService
from app.notifications import password_reset

router = APIRouter(prefix="/platform/auth", tags=["Platform Auth"])


async def _throttle(request: Request, scope: str, subject: str) -> str:
    settings = get_settings()
    ip = client_ip(request)
    await rate_limit.hit(
        rate_limit.key_for(f"{scope}-ip", ip),
        limit=settings.login_ip_rate_limit_attempts,
        window_seconds=settings.login_rate_limit_window_seconds,
    )
    key = rate_limit.key_for(scope, ip, subject)
    await rate_limit.hit(
        key,
        limit=settings.login_rate_limit_attempts,
        window_seconds=settings.login_rate_limit_window_seconds,
    )
    return key


@router.post(
    "/register",
    response_model=ApiResponse[MerchantSession],
    status_code=status.HTTP_201_CREATED,
    summary="Create a merchant account and sign it in",
)
async def register(
    request: Request, data: MerchantRegister, session: AsyncSession = Depends(get_db)
) -> ApiResponse[MerchantSession]:
    await _throttle(request, "merchant-register", data.email)
    if not flags.enabled(flags.PlatformFlag.PUBLIC_SIGNUP):
        raise PermissionDeniedError(
            "Stores are set up by our team. Message us on WhatsApp and we'll send you a private link.",
            error_code=MerchantErrorCode.SIGNUP_CLOSED,
        )
    return ok(await MerchantAuthService(session).register(data), message="Account created")


@router.post(
    "/login",
    response_model=ApiResponse[MerchantSession],
    summary="Sign a merchant account in to the platform",
)
async def login(
    request: Request, data: MerchantLogin, session: AsyncSession = Depends(get_db)
) -> ApiResponse[MerchantSession]:
    key = await _throttle(request, "merchant-login", data.email)
    result = await MerchantAuthService(session).login(data)
    await rate_limit.reset(key)
    return ok(result, message="Login successful")


@router.post(
    "/refresh",
    response_model=ApiResponse[MerchantSession],
    summary="Rotate a platform refresh token",
)
async def refresh(
    request: Request, data: MerchantRefresh, session: AsyncSession = Depends(get_db)
) -> ApiResponse[MerchantSession]:
    settings = get_settings()
    await rate_limit.hit(
        rate_limit.key_for("merchant-refresh", client_ip(request)),
        limit=settings.refresh_rate_limit_attempts,
        window_seconds=settings.login_rate_limit_window_seconds,
    )
    return ok(await MerchantAuthService(session).refresh(data.refresh_token), message="Refreshed")


@router.post("/logout", response_model=ApiResponse[None], summary="Revoke a platform refresh token")
async def logout(data: MerchantRefresh, session: AsyncSession = Depends(get_db)) -> ApiResponse[None]:
    await MerchantAuthService(session).logout(data.refresh_token)
    return ok(None, message="Signed out")


@router.get("/me", response_model=ApiResponse[MerchantAccountRead], summary="The signed-in account")
async def me(account: CurrentAccount) -> ApiResponse[MerchantAccountRead]:
    return ok(MerchantAccountRead.model_validate(account), message="Account")


@router.patch("/me", response_model=ApiResponse[MerchantAccountRead], summary="Edit the signed-in account's name and phone")
async def update_me(
    data: MerchantProfileUpdate, account: CurrentAccount, session: AsyncSession = Depends(get_db)
) -> ApiResponse[MerchantAccountRead]:
    updated = await MerchantAuthService(session).update_profile(account, data)
    return ok(updated, message="Profile saved")


class ForgotPassword(BaseModel):
    email: EmailStr


class ResetPassword(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)


@router.post(
    "/password/forgot",
    response_model=ApiResponse[None],
    summary="Email a password reset link (same answer whether or not the account exists)",
)
async def forgot_password(
    request: Request, data: ForgotPassword, session: AsyncSession = Depends(get_db)
) -> ApiResponse[None]:
    await _throttle(request, "merchant-forgot", str(data.email).lower())
    await password_reset.request_reset(session, str(data.email))
    return ok(None, message="If an account uses that email, a reset link is on its way.")


@router.post("/password/reset", response_model=ApiResponse[None], summary="Set a new password from a reset link")
async def reset_password(
    request: Request, data: ResetPassword, session: AsyncSession = Depends(get_db)
) -> ApiResponse[None]:
    await _throttle(request, "merchant-reset", data.token[:16])
    await password_reset.reset_password(session, data.token, data.password)
    return ok(None, message="Password changed. Sign in with your new password.")


class ChangePassword(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)
    # This browser's refresh token: it stays signed in, every other session ends.
    refresh_token: str | None = Field(default=None, max_length=2000)


@router.post("/password/change", response_model=ApiResponse[None], summary="Change the signed-in account's password")
async def change_password(
    request: Request, data: ChangePassword, account: CurrentAccount, session: AsyncSession = Depends(get_db)
) -> ApiResponse[None]:
    await _throttle(request, "merchant-change-password", str(account.id))
    await password_reset.change_password(session, account, data.current_password, data.new_password, data.refresh_token)
    return ok(None, message="Password changed.")
