"""The partner portal API (/partner/...). Every route is 403 while FEATURE_PARTNERS is off."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import bearer_scheme
from app.core import flags, rate_limit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.error_codes import AuthErrorCode
from app.core.exceptions import AuthenticationError, ConflictError
from app.core.request_context import client_ip
from app.core.responses import ApiResponse, ok
from app.merchants.constants import MIN_PASSWORD_LENGTH
from app.partners import portal, service
from app.partners.constants import REFERRAL_REWARD_L1, REFERRAL_REWARD_L2, SALES_COMMISSION
from app.partners.models import MarketingItem, Partner, Payout, PayoutAccount
from app.partners.security import decode_partner_token

router = APIRouter(prefix="/partner", tags=["Partner Portal"], dependencies=[flags.flag_required(flags.PlatformFlag.PARTNERS)])


async def current_partner(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme), session: AsyncSession = Depends(get_db)
) -> Partner:
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Not authenticated", error_code=AuthErrorCode.NOT_AUTHENTICATED)
    partner_id, version = decode_partner_token(credentials.credentials, expected_type="partner_access")
    partner = await session.get(Partner, partner_id)
    if partner is None or partner.status == "suspended" or partner.token_version != version:
        raise AuthenticationError("Invalid authentication credentials", error_code=AuthErrorCode.INVALID_TOKEN)
    return partner


CurrentPartner = Annotated[Partner, Depends(current_partner)]


async def _throttle(request: Request, scope: str, subject: str) -> str:
    settings = get_settings()
    ip = client_ip(request)
    await rate_limit.hit(rate_limit.key_for(f"{scope}-ip", ip), limit=settings.login_ip_rate_limit_attempts,
                         window_seconds=settings.login_rate_limit_window_seconds)  # fmt: skip
    key = rate_limit.key_for(scope, ip, subject.lower())
    await rate_limit.hit(key, limit=settings.login_rate_limit_attempts, window_seconds=settings.login_rate_limit_window_seconds)
    return key


# ------------------------------------------------------------------ schemas


class PartnerRead(BaseModel):
    id: UUID
    email: str
    name: str
    phone: str | None
    city: str | None
    status: str
    referral_code: str
    created_at: datetime
    approved_at: datetime | None
    has_inviter: bool
    can_create_links: bool = False


def _read(p: Partner) -> PartnerRead:
    return PartnerRead(id=p.id, email=p.email, name=p.name, phone=p.phone, city=p.city, status=p.status, referral_code=p.referral_code,
                       created_at=p.created_at, approved_at=p.approved_at, has_inviter=p.parent_id is not None,
                       can_create_links=p.can_create_links and p.status == "active")  # fmt: skip


class PartnerSession(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str
    partner: PartnerRead


class Register(BaseModel):
    email: EmailStr
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)
    name: str = Field(min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=80)
    invite_code: str | None = Field(default=None, max_length=16)
    accept_terms: bool = False


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class Refresh(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=2000)


class Setup(BaseModel):
    token: str = Field(min_length=20, max_length=2000)
    password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)
    accept_terms: bool = False


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=80)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)


class PayoutAccountWrite(BaseModel):
    method: Literal["upi", "bank"]
    holder_name: str = Field(min_length=2, max_length=120)
    upi_id: str | None = Field(default=None, max_length=80)
    account_number: str | None = Field(default=None, max_length=30)
    ifsc: str | None = Field(default=None, max_length=11)


class PayoutAccountRead(BaseModel):
    method: str
    holder_name: str
    masked: str
    verified: bool


class PayoutRead(BaseModel):
    id: UUID
    amount: int
    status: str
    account_masked: str
    requested_at: datetime
    paid_at: datetime | None
    reference: str | None
    note: str | None


def _payout(p: Payout) -> PayoutRead:
    return PayoutRead(id=p.id, amount=p.amount, status=p.status, account_masked=p.account_masked, requested_at=p.requested_at,
                      paid_at=p.paid_at, reference=p.reference, note=p.note)  # fmt: skip


# --------------------------------------------------------------------- auth


@router.get("/codes/{code}", response_model=ApiResponse[dict], summary="Check a partner code (sign-up pages show who referred you)")
async def check_code(code: str, request: Request, session: AsyncSession = Depends(get_db)):
    await rate_limit.hit(rate_limit.key_for("partner-code", client_ip(request)), limit=60, window_seconds=600)
    partner = await service.active_partner_by_code(session, code)
    if partner is None:
        return ok({"valid": False}, message="Unknown code")
    return ok({"valid": True, "code": partner.referral_code, "partner": portal.short_name(partner.name)}, message="Partner code")


@router.post("/auth/register", response_model=ApiResponse[PartnerSession], status_code=201, summary="Become a partner (free)")
async def register(data: Register, request: Request, session: AsyncSession = Depends(get_db)):
    await _throttle(request, "partner-register", data.email)
    partner = await service.register(
        session, email=data.email, password=data.password, name=data.name, phone=data.phone, city=data.city,
        invite_code=data.invite_code, accept_terms=data.accept_terms,
    )  # fmt: skip
    return ok(PartnerSession(**service.tokens(partner), partner=_read(partner)), message="Partner account created")


@router.post("/auth/login", response_model=ApiResponse[PartnerSession], summary="Sign a partner in")
async def login(data: Login, request: Request, session: AsyncSession = Depends(get_db)):
    key = await _throttle(request, "partner-login", data.email)
    partner = await service.login(session, data.email, data.password)
    await rate_limit.reset(key)
    return ok(PartnerSession(**service.tokens(partner), partner=_read(partner)), message="Login successful")


@router.post("/auth/setup", response_model=ApiResponse[PartnerSession], summary="A partner the team added chooses a password and accepts the terms")
async def finish_setup(data: Setup, request: Request, session: AsyncSession = Depends(get_db)):
    await rate_limit.hit(rate_limit.key_for("partner-setup", client_ip(request)), limit=20, window_seconds=600)
    partner = await service.finish_setup(session, data.token, data.password, data.accept_terms)
    return ok(PartnerSession(**service.tokens(partner), partner=_read(partner)), message="Welcome")


@router.post("/auth/refresh", response_model=ApiResponse[PartnerSession], summary="New partner tokens")
async def refresh(data: Refresh, request: Request, session: AsyncSession = Depends(get_db)):
    await rate_limit.hit(rate_limit.key_for("partner-refresh", client_ip(request)), limit=get_settings().refresh_rate_limit_attempts,
                         window_seconds=get_settings().login_rate_limit_window_seconds)  # fmt: skip
    partner_id, version = decode_partner_token(data.refresh_token, expected_type="partner_refresh")
    partner = await session.get(Partner, partner_id)
    if partner is None or partner.status == "suspended" or partner.token_version != version:
        raise AuthenticationError("Invalid authentication token", error_code=AuthErrorCode.INVALID_TOKEN)
    return ok(PartnerSession(**service.tokens(partner), partner=_read(partner)), message="Refreshed")


# ------------------------------------------------------------------- portal


@router.get("/me", response_model=ApiResponse[PartnerRead], summary="The signed-in partner")
async def me(partner: CurrentPartner):
    return ok(_read(partner), message="Partner")


@router.patch("/me", response_model=ApiResponse[PartnerRead], summary="Edit name, phone and city")
async def update_me(data: ProfileUpdate, partner: CurrentPartner, session: AsyncSession = Depends(get_db)):
    for field in ("name", "phone", "city"):
        value = getattr(data, field)
        if value is not None:
            setattr(partner, field, value.strip() or None if field != "name" else value.strip())
    await session.commit()
    return ok(_read(partner), message="Profile saved")


@router.post("/me/password", response_model=ApiResponse[PartnerSession], summary="Change password (signs out other sessions)")
async def change_password(data: PasswordChange, partner: CurrentPartner, session: AsyncSession = Depends(get_db)):
    partner = await service.change_password(session, partner, data.current_password, data.new_password)
    return ok(PartnerSession(**service.tokens(partner), partner=_read(partner)), message="Password changed")


@router.get("/overview", response_model=ApiResponse[dict], summary="Earnings and counts")
async def overview(partner: CurrentPartner, session: AsyncSession = Depends(get_db)):
    return ok(await portal.overview(session, partner), message="Overview")


@router.get("/customers", response_model=ApiResponse[list[dict]], summary="Customers you brought")
async def customers(partner: CurrentPartner, session: AsyncSession = Depends(get_db)):
    return ok(await portal.customers_list(session, partner), message="Customers")


@router.get("/network", response_model=ApiResponse[dict], summary="Partners you invited, two levels")
async def network(partner: CurrentPartner, session: AsyncSession = Depends(get_db)):
    return ok(await portal.network(session, partner), message="Network")


@router.get("/links", response_model=ApiResponse[dict], summary="Your customer and partner links")
async def links(partner: CurrentPartner, session: AsyncSession = Depends(get_db)):
    settings = get_settings()
    root = f"https://{settings.platform_root_domain}"
    console = settings.console_base_url
    net = await portal.network(session, partner)
    active = partner.status == "active"
    return ok({
        "code": partner.referral_code,
        "active": active,
        "customer_link": f"{console}/register?partner={partner.referral_code}",
        "partner_link": f"{console}/partner/register?invite={partner.referral_code}" if active and net["slots_left"] > 0 else None,
        "slots_left": net["slots_left"],
        "website": root,
    }, message="Links")  # fmt: skip


@router.get("/ledger", response_model=ApiResponse[list[dict]], summary="Your earnings, one row each")
async def ledger(partner: CurrentPartner, session: AsyncSession = Depends(get_db), kind: Literal["all", "commissions", "rewards"] = "all"):
    kinds = {"commissions": (SALES_COMMISSION,), "rewards": (REFERRAL_REWARD_L1, REFERRAL_REWARD_L2)}.get(kind)
    return ok(await portal.ledger(session, partner, kinds), message="Ledger")


@router.get("/payout-account", response_model=ApiResponse[PayoutAccountRead | None], summary="Where you are paid (masked)")
async def payout_account(partner: CurrentPartner, session: AsyncSession = Depends(get_db)):
    account = await session.scalar(select(PayoutAccount).where(PayoutAccount.partner_id == partner.id))
    if account is None:
        return ok(None, message="No payout details yet")
    return ok(PayoutAccountRead(method=account.method, holder_name=account.holder_name, masked=account.masked,
                                verified=account.verified_at is not None), message="Payout details")  # fmt: skip


@router.put("/payout-account", response_model=ApiResponse[PayoutAccountRead], summary="Save where you are paid")
async def save_payout_account(data: PayoutAccountWrite, partner: CurrentPartner, session: AsyncSession = Depends(get_db)):
    account = await service.save_payout_account(session, partner, method=data.method, holder_name=data.holder_name,
                                                upi_id=data.upi_id, account_number=data.account_number, ifsc=data.ifsc)  # fmt: skip
    return ok(PayoutAccountRead(method=account.method, holder_name=account.holder_name, masked=account.masked, verified=False),
              message="Saved. The team will verify it before your next payout.")  # fmt: skip


@router.get("/payouts", response_model=ApiResponse[list[PayoutRead]], summary="Your payout requests")
async def payouts(partner: CurrentPartner, session: AsyncSession = Depends(get_db)):
    rows = (await session.scalars(select(Payout).where(Payout.partner_id == partner.id).order_by(Payout.requested_at.desc()))).all()
    return ok([_payout(p) for p in rows], message="Payouts")


@router.post("/payouts", response_model=ApiResponse[PayoutRead], status_code=201, summary="Ask to be paid what is available")
async def request_payout(partner: CurrentPartner, session: AsyncSession = Depends(get_db)):
    if partner.status != "active":
        raise ConflictError("Your partner account is waiting for approval.")
    return ok(_payout(await service.request_payout(session, partner)), message="Payout requested")


@router.get("/marketing", response_model=ApiResponse[list[dict]], summary="The Marketing Kit")
async def marketing(partner: CurrentPartner, session: AsyncSession = Depends(get_db)):
    rows = (await session.scalars(
        select(MarketingItem).where(MarketingItem.is_published.is_(True)).order_by(MarketingItem.kind, MarketingItem.sort_order)
    )).all()  # fmt: skip
    return ok([{"id": m.id, "kind": m.kind, "title": m.title, "body": m.body, "url": m.url} for m in rows], message="Marketing kit")
