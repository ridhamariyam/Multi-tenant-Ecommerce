"""A brand connects its own Razorpay account (Settings → Payments)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.dependencies import AUDITED
from app.auth.dependencies import require_admin, require_permission
from app.auth.permissions import Permission
from app.core.config import get_settings
from app.core.database import get_db
from app.core.error_codes import CommonErrorCode
from app.core.exceptions import PermissionDeniedError
from app.core.responses import ApiResponse, ok
from app.payments import gateway
from app.tenants.resolver import CurrentTenant
from app.users.models import User

router = APIRouter(prefix="/admin/payment-gateway", tags=["Admin-Payments"], dependencies=AUDITED)


class GatewayRead(BaseModel):
    # "own": the brand's Razorpay account; "platform": the operator's (own store only);
    # "none": online payment is off until the brand connects an account.
    source: str
    connected: bool
    is_enabled: bool
    key_id: str | None
    mode: str | None  # "live" | "test"
    has_webhook_secret: bool
    verified_at: datetime | None
    webhook_url: str
    # False until Razorpay approves "Connect with Razorpay": the Ecommee team
    # enters keys (super admin); merchants ask for help instead.
    merchant_keys: bool = False
    # "Connect with Razorpay" (OAuth) is switched on for this platform.
    oauth: bool = False


class GatewayUpdate(BaseModel):
    key_id: str = Field(min_length=8, max_length=64)
    # Leave empty to keep the stored secret (same key id only).
    key_secret: str | None = Field(default=None, max_length=200)
    webhook_secret: str | None = Field(default=None, max_length=200)
    is_enabled: bool = True


def webhook_url(tenant_id) -> str:
    settings = get_settings()
    base = (settings.public_api_url or f"https://api.{settings.platform_root_domain}").rstrip("/")
    return f"{base}{settings.api_v1_prefix}/payments/razorpay/webhook/{tenant_id}"


async def _read(session: AsyncSession, tenant_id) -> GatewayRead:
    account = await gateway.account_for(session, tenant_id)
    if account is not None:
        return GatewayRead(
            source="own",
            connected=account.is_enabled,
            is_enabled=account.is_enabled,
            key_id=account.key_id,
            mode="live" if account.is_live else "test",
            has_webhook_secret=account.webhook_secret_encrypted is not None,
            verified_at=account.verified_at,
            webhook_url=webhook_url(tenant_id),
            merchant_keys=get_settings().merchant_razorpay_keys,
            oauth=get_settings().feature_razorpay_oauth,
        )
    platform = await gateway.uses_platform_keys(session, tenant_id)
    key_id = get_settings().razorpay_key_id if platform else None
    return GatewayRead(
        source="platform" if platform else "none",
        connected=bool(platform and key_id),
        is_enabled=bool(platform and key_id),
        key_id=key_id,
        mode=("live" if key_id.startswith("rzp_live_") else "test") if key_id else None,
        has_webhook_secret=bool(platform and get_settings().razorpay_webhook_secret),
        verified_at=None,
        webhook_url=webhook_url(tenant_id),
        merchant_keys=get_settings().merchant_razorpay_keys,
        oauth=get_settings().feature_razorpay_oauth,
    )


@router.get("", response_model=ApiResponse[GatewayRead], summary="This store's Razorpay account")
async def get_gateway(
    tenant: CurrentTenant,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(require_permission(Permission.SETTINGS_VIEW, legacy_staff=True)),
) -> ApiResponse[GatewayRead]:
    return ok(await _read(session, user.tenant_id), message="Payment gateway")


@router.put("", response_model=ApiResponse[GatewayRead], summary="Connect or update the Razorpay account")
async def put_gateway(
    data: GatewayUpdate,
    tenant: CurrentTenant,
    session: AsyncSession = Depends(get_db),
    # Where shoppers' money goes: the store owner (admin) only, never staff.
    user: User = Depends(require_admin),
) -> ApiResponse[GatewayRead]:
    # Until Razorpay approves Ecommee as a Technology Partner ("Connect with
    # Razorpay"), merchants don't enter API keys: the team does, from the super
    # admin, after a "Request help connecting Razorpay". Saved keys keep working.
    if not get_settings().merchant_razorpay_keys:
        raise PermissionDeniedError(
            "Razorpay is connected by the Ecommee team. Use \"Request help connecting Razorpay\" and we'll set it up.",
            error_code=CommonErrorCode.FEATURE_DISABLED,
            details=[{"reason": "razorpay_by_team"}],
        )
    await gateway.save_account(
        session,
        user.tenant_id,
        key_id=data.key_id,
        key_secret=data.key_secret,
        webhook_secret=data.webhook_secret,
        is_enabled=data.is_enabled,
        user_id=user.id,
    )
    return ok(await _read(session, user.tenant_id), message="Razorpay account connected")


@router.delete("", response_model=ApiResponse[GatewayRead], summary="Disconnect the Razorpay account")
async def delete_gateway(
    tenant: CurrentTenant,
    session: AsyncSession = Depends(get_db),
    # Where shoppers' money goes: the store owner (admin) only, never staff.
    user: User = Depends(require_admin),
) -> ApiResponse[GatewayRead]:
    if not get_settings().merchant_razorpay_keys:
        raise PermissionDeniedError(
            "Razorpay is managed by the Ecommee team. Message us on WhatsApp to change or disconnect it.",
            error_code=CommonErrorCode.FEATURE_DISABLED,
            details=[{"reason": "razorpay_by_team"}],
        )
    account = await gateway.account_for(session, user.tenant_id)
    if account is not None:
        await session.delete(account)
        await session.commit()
    return ok(await _read(session, user.tenant_id), message="Razorpay account disconnected")


# ------------------------------------------------- "Connect with Razorpay" (OAuth)
# Ready behind the razorpay_oauth switch for when Razorpay approves Ecommee as a
# Technology Partner. Until then it answers FEATURE_DISABLED and the team enters
# keys from the super admin. The token exchange is finished once the partner
# app's client id/secret and redirect URL exist.

class OAuthStart(BaseModel):
    authorize_url: str


@router.post("/oauth/start", response_model=ApiResponse[OAuthStart], summary="Start Connect with Razorpay (switched off until partner approval)")
async def oauth_start(
    tenant: CurrentTenant,
    # Where shoppers' money goes: the store owner (admin) only, never staff.
    user: User = Depends(require_admin),
) -> ApiResponse[OAuthStart]:
    from urllib.parse import urlencode

    from app.lifecycle.preview import make_token

    settings = get_settings()
    client_id = settings.razorpay_oauth_client_id
    if not settings.feature_razorpay_oauth or not client_id:
        raise PermissionDeniedError(
            "Connect with Razorpay isn't available yet. Use \"Request help connecting Razorpay\".",
            error_code=CommonErrorCode.FEATURE_DISABLED,
            details=[{"flag": "razorpay_oauth"}],
        )
    query = urlencode({
        "response_type": "code", "client_id": client_id, "scope": "read_write",
        "redirect_uri": settings.razorpay_oauth_redirect_url, "state": make_token(user.tenant_id, days=1),
    })  # fmt: skip
    return ok(OAuthStart(authorize_url=f"https://auth.razorpay.com/authorize?{query}"), message="Continue on Razorpay")
