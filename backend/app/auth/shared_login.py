"""Store admins and staff signing in on the shared dashboard, whose address belongs to no store.

At a store's own address nothing changes: the address names the store. Elsewhere the store is
the one where this email (or phone) and password belong to an active login of that role. The
request can't name a store, and a wrong login gets the same answer as everywhere else.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.constants import STAFF_ROLES, UserRole, UserStatus
from app.auth.phone import normalize_phone
from app.auth.schemas import PasswordLoginPayload, RefreshPayload
from app.auth.security import decode_token, spend_dummy_verification, verify_password
from app.core import rate_limit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.error_codes import AuthErrorCode, TenantErrorCode
from app.core.exceptions import AuthenticationError, NotFoundError
from app.core.request_context import client_ip
from app.tenants.models import Tenant
from app.tenants.resolver import active_tenant, resolve_tenant
from app.users.models import User

MOST_STORES = 10  # one person working for more stores than this signs in at the store's address


async def _by_address(request: Request, session: AsyncSession) -> Tenant | None:
    """The store whose address this is; None at an address of no store. A paused store still says so."""
    try:
        return await resolve_tenant(request, session)
    except NotFoundError as exc:
        if exc.error_code != TenantErrorCode.UNKNOWN_STOREFRONT:
            raise
        return None


async def _store_for(request: Request, data: PasswordLoginPayload, session: AsyncSession, role: UserRole) -> Tenant:
    tenant = await _by_address(request, session)
    if tenant is not None:
        return tenant
    settings, ip, value = get_settings(), client_ip(request), data.identifier.strip().lower()
    window = settings.login_rate_limit_window_seconds
    await rate_limit.hit(rate_limit.key_for("shared-login-ip", ip), limit=settings.otp_ip_rate_limit_attempts, window_seconds=window)
    key = rate_limit.key_for("shared-login", ip, role.value, value)
    await rate_limit.hit(key, limit=settings.login_rate_limit_attempts, window_seconds=window)

    wrong = AuthenticationError("Invalid credentials", error_code=AuthErrorCode.INVALID_CREDENTIALS)
    who = User.email == value
    if "@" not in value:
        try:
            who = User.phone == normalize_phone(value)
        except ValueError:
            await spend_dummy_verification()
            raise wrong from None
    rows = (await session.execute(
        select(User, Tenant).join(Tenant, Tenant.id == User.tenant_id)
        .where(who, User.role == role.value, User.status == UserStatus.ACTIVE.value, User.password_hash.is_not(None), Tenant.is_active.is_(True))
        .order_by(User.created_at).limit(MOST_STORES)
    )).all()  # fmt: skip
    if not rows:
        await spend_dummy_verification()
        raise wrong
    stores = [store for user, store in rows if await verify_password(data.password, user.password_hash)]
    if len(stores) > 1:
        raise AuthenticationError(
            "This login works for more than one store. Ask one of the stores to set a different password for you, then log in again.",
            error_code=AuthErrorCode.INVALID_CREDENTIALS,
        )
    if stores:
        await rate_limit.reset(key)
    # The sign-in itself, checked again and written to that store's log. A wrong password is logged too.
    return stores[0] if stores else rows[0][1]


async def _admin_store(request: Request, data: PasswordLoginPayload, session: AsyncSession = Depends(get_db)) -> Tenant:
    return await _store_for(request, data, session, UserRole.ADMIN)


async def _staff_store(request: Request, data: PasswordLoginPayload, session: AsyncSession = Depends(get_db)) -> Tenant:
    return await _store_for(request, data, session, UserRole.STAFF)


async def _refresh_store(request: Request, data: RefreshPayload, session: AsyncSession = Depends(get_db)) -> Tenant:
    """The store in the signed refresh token, for store admins and staff only. The service then checks the token itself."""
    tenant = await _by_address(request, session)
    if tenant is not None:
        return tenant
    payload = decode_token(data.refresh_token, expected_type="refresh")
    tenant = await active_tenant(session, payload.tenant_id)
    role = await session.scalar(select(User.role).where(User.id == payload.user_id, User.tenant_id == tenant.id)) if tenant else None
    if tenant is None or role not in STAFF_ROLES:
        raise AuthenticationError("Invalid authentication token", error_code=AuthErrorCode.INVALID_TOKEN)
    return tenant


AdminStore = Annotated[Tenant, Depends(_admin_store)]
StaffStore = Annotated[Tenant, Depends(_staff_store)]
StoreOfRefreshToken = Annotated[Tenant, Depends(_refresh_store)]
