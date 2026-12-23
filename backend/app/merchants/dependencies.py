"""Resolve the merchant account behind a platform session token."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import bearer_scheme
from app.core.database import get_db
from app.core.error_codes import AuthErrorCode, MerchantErrorCode
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.merchants.models import MerchantAccount
from app.merchants.security import decode_merchant_token


async def get_current_account(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db),
) -> MerchantAccount:
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Not authenticated", error_code=AuthErrorCode.NOT_AUTHENTICATED)
    payload = decode_merchant_token(credentials.credentials, expected_type="merchant_access")
    account = await session.get(MerchantAccount, payload.account_id)
    if account is None or not account.is_active:
        raise AuthenticationError(
            "Invalid authentication credentials", error_code=AuthErrorCode.INVALID_TOKEN
        )
    return account


CurrentAccount = Annotated[MerchantAccount, Depends(get_current_account)]


async def require_platform_admin_account(account: CurrentAccount) -> MerchantAccount:
    """A super admin, with or without two-step login on (only for setting it up)."""
    if not account.is_platform_admin:
        raise PermissionDeniedError(
            "Platform administrators only",
            error_code=MerchantErrorCode.PLATFORM_ADMIN_REQUIRED,
        )
    return account


def login_code_on() -> bool:
    """Whether signing in may ask for a 6-digit code at all (PLATFORM_ADMIN_LOGIN_CODE)."""
    from app.core.config import get_settings

    return bool(get_settings().platform_admin_login_code)


def two_step_required() -> bool:
    from app.core.config import get_settings

    return login_code_on() and bool(get_settings().platform_admin_two_step_required)


async def require_platform_admin(account: CurrentAccount) -> MerchantAccount:
    """A super admin who has two-step login on (when it is required, the default)."""
    await require_platform_admin_account(account)
    if two_step_required() and not account.two_step_enabled:
        raise PermissionDeniedError(
            "Turn on two-step login to use the platform console.",
            error_code=MerchantErrorCode.TWO_STEP_SETUP_REQUIRED,
        )
    return account


PlatformAdminAccount = Annotated[MerchantAccount, Depends(require_platform_admin_account)]
PlatformAdmin = Annotated[MerchantAccount, Depends(require_platform_admin)]
