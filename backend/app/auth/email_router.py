"""Shoppers' email + password sign-up and sign-in, and which sign-in methods a store offers.

Every route acts on the brand the storefront host resolves to. Sign-up,
sign-in and reset requests are rate limited per brand + IP + email (and per
brand + IP overall) with the shared limiter.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import email_password
from app.auth.dependencies import CurrentUser
from app.auth.schemas import TokenPair
from app.auth.service import AuthService
from app.core import rate_limit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.request_context import client_ip
from app.core.responses import ApiResponse, ok
from app.subscriptions.constants import Feature
from app.subscriptions.entitlements import get_entitlements, require_feature
from app.tenants.models import Tenant
from app.tenants.resolver import CurrentTenant

router = APIRouter(prefix="/auth/email", tags=["Auth"])
methods_router = APIRouter(prefix="/storefront", tags=["Auth"])

RESET_SENT = "If an account uses that email, we've sent a link to reset the password."


class SignUpPayload(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    name: str | None = Field(default=None, max_length=150)


class LoginPayload(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class TokenPayload(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class ForgotPayload(BaseModel):
    email: str = Field(min_length=1, max_length=254)


class ResetPayload(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(min_length=1, max_length=128)


class VerifiedRead(BaseModel):
    verified: bool
    linked_orders: int


async def _throttle(request: Request, tenant: Tenant, scope: str, address: str) -> str:
    """Per brand + IP overall, and per brand + IP + email. Returns the per-email key."""
    settings = get_settings()
    ip = client_ip(request)
    window = settings.login_rate_limit_window_seconds
    await rate_limit.hit(rate_limit.key_for(f"{scope}-ip", str(tenant.id), ip), limit=settings.otp_ip_rate_limit_attempts, window_seconds=window)
    key = rate_limit.key_for(scope, str(tenant.id), ip, address.strip().lower())
    await rate_limit.hit(key, limit=settings.login_rate_limit_attempts, window_seconds=window)
    return key


@router.post("/signup", response_model=ApiResponse[TokenPair], status_code=status.HTTP_201_CREATED, summary="Create a shopper account with email and password")
async def sign_up(request: Request, data: SignUpPayload, tenant: CurrentTenant, session: AsyncSession = Depends(get_db)):
    await require_feature(session, tenant.id, Feature.CUSTOMER_ACCOUNTS)
    await _throttle(request, tenant, "email-signup", data.email)
    user = await email_password.sign_up(session, tenant, address=data.email, password=data.password, name=data.name)
    tokens = await AuthService(session, tenant)._issue_tokens(user)
    await session.commit()
    return ok(tokens, message="Account created. Check your email to confirm your address.")


@router.post("/login", response_model=ApiResponse[TokenPair], summary="Sign in with email and password")
async def login(request: Request, data: LoginPayload, tenant: CurrentTenant, session: AsyncSession = Depends(get_db)):
    await require_feature(session, tenant.id, Feature.CUSTOMER_ACCOUNTS)
    key = await _throttle(request, tenant, "email-login", data.email)
    user = await email_password.authenticate(session, tenant, address=data.email, password=data.password)
    tokens = await AuthService(session, tenant)._issue_tokens(user)
    await session.commit()
    await rate_limit.reset(key)
    return ok(tokens, message="Login successful")


@router.post("/verify", response_model=ApiResponse[VerifiedRead], summary="Confirm an email address (link from the email)")
async def verify(data: TokenPayload, tenant: CurrentTenant, session: AsyncSession = Depends(get_db)):
    _, linked = await email_password.verify_email(session, tenant, data.token)
    return ok(VerifiedRead(verified=True, linked_orders=linked), message="Email confirmed")


@router.post("/verify/resend", response_model=ApiResponse[None], summary="Send the confirmation email again")
async def resend(request: Request, user: CurrentUser, tenant: CurrentTenant, session: AsyncSession = Depends(get_db)):
    if user.tenant_id != tenant.id or not user.email or user.email_verified_at is not None or not user.password_hash:
        return ok(None, message="Nothing to confirm")
    await _throttle(request, tenant, "email-verify-resend", user.email)
    await email_password.send_verification(session, tenant, user, user.email)
    await session.commit()
    return ok(None, message="Confirmation email sent")


@router.post("/password/forgot", response_model=ApiResponse[None], summary="Email a password reset link")
async def forgot(request: Request, data: ForgotPayload, tenant: CurrentTenant, session: AsyncSession = Depends(get_db)):
    await _throttle(request, tenant, "email-reset", data.email)
    await email_password.request_reset(session, tenant, data.email)
    # The same answer for "no such account" and "sent": no account enumeration.
    return ok(None, message=RESET_SENT)


@router.post("/password/reset", response_model=ApiResponse[None], summary="Set a new password (link from the email)")
async def reset(request: Request, data: ResetPayload, tenant: CurrentTenant, session: AsyncSession = Depends(get_db)):
    await _throttle(request, tenant, "email-reset-confirm", data.token[:16])
    await email_password.reset_password(session, tenant, data.token, data.password)
    return ok(None, message="Password changed. Sign in with your new password.")


class SignInMethods(BaseModel):
    guest_checkout: bool
    email_password: bool
    google: bool
    google_client_id: str | None
    # Development and test only: a stand-in for Google's button (production refuses it).
    google_mock: bool
    phone_otp: bool


@methods_router.get("/auth-methods", response_model=ApiResponse[SignInMethods], summary="How shoppers can sign in at this store")
async def sign_in_methods(tenant: CurrentTenant, session: AsyncSession = Depends(get_db)):
    """Guest checkout on every plan; email, Google and phone sign-in from Growth (customer accounts)."""
    settings = get_settings()
    ent = await get_entitlements(session, tenant.id)
    from app.auth.otp import get_otp_provider
    from app.subscriptions.metering import has_room

    # Hidden when the plan lacks it, no provider is set up, or the month's messages (and packs) are used up.
    accounts = ent.has(Feature.CUSTOMER_ACCOUNTS)
    phone = accounts and ent.has(Feature.PHONE_OTP) and get_otp_provider() is not None and await has_room(session, tenant.id, "message")
    return ok(
        SignInMethods(
            guest_checkout=True,
            email_password=accounts,
            google=accounts and (bool(settings.google_client_id) or settings.google_auth_mock),
            google_client_id=settings.google_client_id or None,
            google_mock=settings.google_auth_mock,
            phone_otp=phone,
        ),
        message="Sign-in methods",
    )
