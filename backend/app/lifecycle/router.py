"""Lifecycle API: the merchant's view of its store's progress and requests, and
the Ecommee team's client list, inbox, overrides, salespeople and commissions."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_platform_action
from app.brands.dependencies import BrandManager
from app.core import flags
from app.core.config import get_settings
from app.core.database import get_db
from app.core.error_codes import BrandErrorCode
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.responses import ApiResponse, ok
from app.lifecycle import models as m
from app.lifecycle import go_live, removal, service
from app.lifecycle.models import ChangeRequest, Salesperson, StoreSetup, TeamNotification
from app.lifecycle.preview import make_token
from app.merchants.dependencies import CurrentAccount, PlatformAdmin
from app.client_links.service import refuse_second_finder
from app.subscriptions.audit import record_platform_event
from app.tenants.models import Tenant
from app.tenants.resolver import CurrentTenant

router = APIRouter(tags=["Lifecycle"])

DOMAIN = re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


# ------------------------------------------------------------------ schemas


class StageRead(BaseModel):
    stage: str
    stage_label: str
    stages: list[dict[str, str]]
    setup_started_at: datetime | None
    setup_deadline: date | None
    deadline_days_left: int | None
    free_revisions: int
    revisions_used: int
    review_at: datetime | None
    first_paid_at: datetime | None
    live_at: datetime | None
    build_price: int | None
    # The build day by day, with the expected live date (service.timeline).
    timeline: dict[str, Any] | None = None


class ChangeRequestRead(BaseModel):
    id: UUID
    description: str
    status: str
    charged: bool
    quote_amount: int | None
    requested_by: str | None
    created_at: datetime
    resolved_at: datetime | None


class MerchantLifecycleRead(StageRead):
    preview_url: str | None
    build_balance: int = 0  # Custom: the rest of the build price, due before going live (paise)
    first_payment_done: bool = False  # the first month (or year) is paid, waiting for go-live or already running
    paused: bool
    razorpay_connected: bool
    razorpay_help_open: bool
    domain_request_open: bool
    change_requests: list[ChangeRequestRead]
    support_whatsapp: str


class ChangeRequestCreate(BaseModel):
    description: str = Field(min_length=3, max_length=2000)


class HelpRequest(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class DomainRequest(BaseModel):
    domain: str = Field(min_length=4, max_length=253)
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("domain")
    @classmethod
    def _domain(cls, value: str) -> str:
        value = value.strip().lower().removeprefix("https://").removeprefix("http://").strip("/")
        if not DOMAIN.match(value):
            raise ValueError("Enter a domain like theirshop.com")
        return value


class ClientRead(BaseModel):
    tenant_id: UUID
    name: str
    slug: str
    subdomain: str | None
    published: bool
    plan_code: str | None
    plan_name: str | None
    billing_period: str | None
    subscription_status: str | None
    billing_provider: str | None
    billing_exempt: bool
    feature_overrides: dict[str, bool]
    limit_overrides: dict[str, int] = {}
    in_setup: bool
    # The private review link, while the store isn't public.
    preview_url: str | None = None
    # When the store pauses by itself if nothing is paid (None: it doesn't).
    pause_on: datetime | None = None
    never_auto_pause: bool = False
    paused: bool
    paused_by_team: bool
    paused_reason: str | None
    next_payment_at: datetime | None
    razorpay_connected: bool
    salesperson_id: UUID | None
    salesperson: str | None
    commission_amount: int | None
    open_notifications: int
    setup: StageRead
    # Paid through a client link: what they bought, who found them and what they accepted.
    from_link: dict[str, Any] | None = None
    build_balance: int = 0
    # What it has beside its plan, and its own domains with their expiry dates.
    addons: list[dict[str, Any]] = []
    domains: list[dict[str, Any]] = []
    # Who to contact: the brand owner's account (empty for a store with no owner).
    owner_name: str | None = None
    owner_email: str | None = None
    owner_phone: str | None = None
    created_at: datetime | None = None
    # The team closed this client (app.lifecycle.removal).
    closed_at: datetime | None = None
    # Only right after a move to Review: the one-time set-password link that was emailed, to send on WhatsApp too.
    set_password_link: str | None = None


class SetupUpdate(BaseModel):
    stage: str | None = None
    confirm_unpaid: bool = False  # with stage LIVE: see GoLiveRequest
    setup_deadline: date | None = None
    free_revisions: int | None = Field(default=None, ge=0, le=20)
    revisions_used: int | None = Field(default=None, ge=0, le=100)
    build_price: int | None = Field(default=None, ge=0, le=100_000_000)
    salesperson_id: UUID | None = None
    clear_salesperson: bool = False
    commission_amount: int | None = Field(default=None, ge=0, le=10_000_000)
    clear_commission: bool = False
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("stage")
    @classmethod
    def _stage(cls, value: str | None) -> str | None:
        if value is not None and value not in m.STAGES:
            raise ValueError("Unknown stage")
        return value


class GoLiveRequest(BaseModel):
    # The team has seen that no first payment is recorded and opens the store anyway.
    confirm_unpaid: bool = False


class LatePaymentUpdate(BaseModel):
    # Added to the date the store would pause (or to now, if that has passed).
    extra_days: int | None = Field(default=None, ge=1, le=60)
    never_auto_pause: bool | None = None


class PauseRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


class OverridesUpdate(BaseModel):
    billing_exempt: bool
    feature_overrides: dict[str, bool]
    # Left out: the store's limit overrides stay as they are.
    limit_overrides: dict[str, int] | None = None

    @field_validator("limit_overrides")
    @classmethod
    def _limits(cls, value: dict[str, int] | None) -> dict[str, int] | None:
        if value is None:
            return None
        allowed = {"products", "photos", "staff"}
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"Unknown limits: {', '.join(sorted(unknown))}")
        if any(not 0 <= v <= 100000 for v in value.values()):
            raise ValueError("A limit must be between 0 and 100000")
        return dict(value)

    @field_validator("feature_overrides")
    @classmethod
    def _known(cls, value: dict[str, bool]) -> dict[str, bool]:
        from app.subscriptions.constants import FEATURES, NEVER_FEATURES, NOT_INCLUDED_FEATURES

        unknown = set(value) - set(FEATURES)
        if unknown:
            raise ValueError(f"Unknown features: {', '.join(sorted(unknown))}")
        refused = {k for k, on in value.items() if on and k in {f.value for f in NEVER_FEATURES | NOT_INCLUDED_FEATURES}}
        if refused:
            raise ValueError(f"Not offered right now: {', '.join(sorted(refused))}")
        return {k: bool(v) for k, v in value.items()}


class SalespersonWrite(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=255)
    is_active: bool = True
    city: str | None = Field(default=None, max_length=80)
    address: str | None = Field(default=None, max_length=1000)
    # Where their commission is paid: UPI, or a bank account (number kept encrypted).
    upi_id: str | None = Field(default=None, max_length=100)
    bank_holder_name: str | None = Field(default=None, max_length=120)
    bank_account_number: str | None = Field(default=None, max_length=30)
    bank_ifsc: str | None = Field(default=None, max_length=11)
    notes: str | None = Field(default=None, max_length=2000)
    # Paise per client payment for their clients without an amount of their own; None = the platform default.
    commission_amount: int | None = Field(default=None, ge=0, le=10_000_000)

    @field_validator("phone", "city", "address", "upi_id", "bank_holder_name", "notes")
    @classmethod
    def _blank_is_none(cls, value: str | None) -> str | None:
        return (value or "").strip() or None

    @field_validator("upi_id")
    @classmethod
    def _upi(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[A-Za-z0-9._-]{2,}@[A-Za-z][A-Za-z0-9.]{1,}", value):
            raise ValueError("Enter a UPI ID like name@okbank")
        return value

    @field_validator("bank_account_number")
    @classmethod
    def _account(cls, value: str | None) -> str | None:
        value = re.sub(r"[\s-]", "", value or "")
        if not value:
            return None
        if not re.fullmatch(r"\d{6,20}", value):
            raise ValueError("A bank account number has 6 to 20 digits")
        return value

    @field_validator("bank_ifsc")
    @classmethod
    def _ifsc(cls, value: str | None) -> str | None:
        value = (value or "").strip().upper()
        if not value:
            return None
        if not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", value):
            raise ValueError("Enter an 11-character IFSC like SBIN0001234")
        return value

    @field_validator("email")
    @classmethod
    def _email(cls, value: str | None) -> str | None:
        value = (value or "").strip().lower()
        if not value:
            return None
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Enter a valid email address")
        return value


class SalespersonRead(SalespersonWrite):
    id: UUID
    clients: int
    has_login: bool = False


class SalesClientRead(BaseModel):
    tenant_id: UUID
    name: str
    store_url: str | None
    stage: str
    first_paid_at: datetime | None
    commission_until: datetime | None
    commission: int
    commission_on_hold: bool = False


class SalesMonthRead(BaseModel):
    month: str
    payments: int
    total: int


class SalesOverview(BaseModel):
    """What a salesperson sees: their clients and what they've earned (or the team sees for them)."""

    id: UUID
    name: str
    email: str | None
    phone: str | None
    is_active: bool
    city: str | None = None
    clients: list[SalesClientRead]
    months: list[SalesMonthRead]
    this_month: list[CommissionLineRead]
    total_this_month: int
    can_create_links: bool = False


class SalesLoginRead(BaseModel):
    email: str
    set_password_link: str


class NotificationRead(BaseModel):
    id: UUID
    tenant_id: UUID | None
    client: str | None
    kind: str
    kind_label: str
    title: str
    body: str | None
    status: str
    created_at: datetime
    resolved_at: datetime | None
    resolved_by: str | None


class ChangeRequestUpdate(BaseModel):
    status: str | None = None
    charged: bool | None = None
    quote_amount: int | None = Field(default=None, ge=0, le=100_000_000)

    @field_validator("status")
    @classmethod
    def _status(cls, value: str | None) -> str | None:
        if value is not None and value not in m.CHANGE_STATUSES:
            raise ValueError("Unknown status")
        return value


class CommissionLineRead(BaseModel):
    salesperson_id: UUID
    salesperson: str
    tenant_id: UUID
    client: str
    payment_id: UUID
    receipt_number: str | None
    paid_at: datetime
    payment_amount: int
    commission: int


SalesOverview.model_rebuild()


class CommissionReport(BaseModel):
    month: str
    default_commission: int
    totals: list[dict[str, Any]]
    lines: list[CommissionLineRead]
    total: int


class RazorpayKeys(BaseModel):
    key_id: str = Field(min_length=8, max_length=64)
    key_secret: str | None = Field(default=None, max_length=128)
    webhook_secret: str | None = Field(default=None, max_length=128)
    is_enabled: bool = True


# ------------------------------------------------------------------ helpers


def _stage_read(setup: StoreSetup) -> dict[str, Any]:
    timeline = service.timeline(setup) if flags.enabled(flags.PlatformFlag.CLIENT_LINKS) else None
    return {
        "stage": setup.stage,
        "stage_label": "Ready to build" if timeline and timeline["ready_to_build"] else m.STAGE_LABELS[setup.stage],
        "timeline": timeline,
        "stages": [{"key": s, "label": m.STAGE_LABELS[s]} for s in m.STAGES],
        "setup_started_at": setup.setup_started_at,
        "setup_deadline": setup.setup_deadline,
        "deadline_days_left": service.deadline_days_left(setup),
        "free_revisions": setup.free_revisions,
        "revisions_used": setup.revisions_used,
        "review_at": setup.review_at,
        "first_paid_at": setup.first_paid_at,
        "live_at": setup.live_at,
        "build_price": setup.build_price,
    }


def _change_read(c: ChangeRequest) -> ChangeRequestRead:
    return ChangeRequestRead(
        id=c.id, description=c.description, status=c.status, charged=c.charged, quote_amount=c.quote_amount,
        requested_by=c.requested_by, created_at=c.created_at, resolved_at=c.resolved_at,
    )  # fmt: skip


async def _open(session: AsyncSession, tenant_id: UUID, kind: str) -> bool:
    return bool(
        await session.scalar(
            select(func.count()).where(
                TeamNotification.tenant_id == tenant_id, TeamNotification.kind == kind, TeamNotification.status == "OPEN"
            )
        )
    )


def preview_url(subdomain: str | None, tenant_id: UUID) -> str | None:
    if not subdomain:
        return None
    settings = get_settings()
    base = settings.storefront_url_template.format(subdomain=subdomain, root=settings.platform_root_domain).rstrip("/")
    return f"{base}/?preview={make_token(tenant_id)}"


async def _tenant(session: AsyncSession, tenant_id: UUID) -> Tenant:
    tenant = await session.get(Tenant, tenant_id)
    if tenant is None:
        raise NotFoundError("Brand not found", error_code=BrandErrorCode.NOT_FOUND)
    return tenant


async def _subscription(session: AsyncSession, tenant_id: UUID):
    from app.subscriptions.models import BrandSubscription

    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id).with_for_update())
    if sub is None:
        raise NotFoundError("This store has no plan", error_code=BrandErrorCode.NOT_FOUND)
    return sub


# ----------------------------------------------------------------- merchant


@router.get("/brand/lifecycle", response_model=ApiResponse[MerchantLifecycleRead], summary="Where this store is, and its requests")
async def my_lifecycle(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    from app.payments import gateway
    from app.stores.models import Store
    from app.charges.build import balance
    from app.subscriptions.constants import SUPPORT_WHATSAPP
    from app.subscriptions.payments import first_period_paid
    from app.subscriptions.service import SubscriptionService

    setup = await service.get_setup(session, tenant.id)
    store = await session.scalar(select(Store).where(Store.tenant_id == tenant.id))
    changes = (
        await session.scalars(
            select(ChangeRequest).where(ChangeRequest.tenant_id == tenant.id).order_by(ChangeRequest.created_at.desc()).limit(50)
        )
    ).all()
    data = MerchantLifecycleRead(
        **_stage_read(setup),
        preview_url=preview_url(store.subdomain if store else None, tenant.id) if not (store and store.published) else None,
        build_balance=await balance(session, tenant.id),
        first_payment_done=await first_period_paid(session, tenant.id),
        paused=await SubscriptionService(session, tenant.id).paused(),
        razorpay_connected=await gateway.public_key_id(session, tenant.id) is not None,
        razorpay_help_open=await _open(session, tenant.id, m.NOTE_RAZORPAY_HELP),
        domain_request_open=await _open(session, tenant.id, m.NOTE_DOMAIN_REQUEST),
        change_requests=[_change_read(c) for c in changes],
        support_whatsapp=SUPPORT_WHATSAPP,
    )
    await session.commit()
    return ok(data, message="Store progress")


@router.post("/brand/change-requests", response_model=ApiResponse[ChangeRequestRead], status_code=201, summary="Ask for a change")
async def create_change_request(
    data: ChangeRequestCreate, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)
):
    change = await service.request_change(session, tenant.id, data.description, getattr(user, "email", None))
    await session.commit()
    return ok(_change_read(change), message="Change request sent")


@router.post("/brand/approve-preview", response_model=ApiResponse[dict], summary="The client is happy with the preview")
async def approve_preview(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    flags.require_enabled(flags.PlatformFlag.CLIENT_LINKS)
    setup = await service.approve_preview(session, tenant.id, tenant.name)
    data = _stage_read(setup)
    await session.commit()
    return ok({"timeline": data["timeline"]}, message="Thank you. We'll finish and make your store live.")


@router.post("/brand/help/razorpay", response_model=ApiResponse[dict], status_code=201, summary="Ask the team to connect Razorpay")
async def razorpay_help(data: HelpRequest, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    contact = " · ".join(x for x in (getattr(user, "name", None), getattr(user, "email", None), getattr(user, "phone", None)) if x)
    new = await service.notify(
        session, m.NOTE_RAZORPAY_HELP, tenant.id, f"{tenant.name} needs help connecting Razorpay",
        "\n".join(x for x in (f"Contact: {contact}" if contact else None, data.note) if x),
        key=f"razorpay-help:{tenant.id}:{datetime.now(timezone.utc):%Y-%m-%d}",
    )  # fmt: skip
    await session.commit()
    return ok({"sent": True, "new": new}, message="The Ecommee team will help you connect Razorpay")


@router.post("/brand/domain-request", response_model=ApiResponse[dict], status_code=201, summary="Ask the team to set up your own domain")
async def domain_request(data: DomainRequest, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    from app.subscriptions.constants import Feature
    from app.subscriptions.entitlements import require_feature

    await require_feature(session, tenant.id, Feature.CUSTOM_DOMAINS)
    await service.notify(
        session, m.NOTE_DOMAIN_REQUEST, tenant.id, f"{tenant.name} wants {data.domain}",
        "\n".join(x for x in (f"Domain: {data.domain}", f"Requested by {getattr(user, 'email', '')}", data.note) if x),
        key=f"domain:{tenant.id}:{data.domain}",
    )  # fmt: skip
    await session.commit()
    return ok({"sent": True, "domain": data.domain}, message="Domain request sent: we'll set it up and tell you")


# --------------------------------------------------------------------- team


async def _from_link(session: AsyncSession, tenant_id: UUID) -> dict[str, Any] | None:
    from app.client_links.models import ME, ClientLink
    from app.client_links.prices import LEVELS

    link = await session.scalar(select(ClientLink).where(ClientLink.tenant_id == tenant_id))
    if link is None:
        return None
    return {
        "level": LEVELS[link.level][0], "own_domain": link.own_domain, "found_by": link.found_by_name or "You",
        "commission": "Commission to be decided" if link.found_by != ME else None,
        "accepted_at": link.accepted_at, "accepted_policies": link.accepted_policies, "paid_at": link.paid_at,
    }  # fmt: skip


async def _addons_read(session: AsyncSession, tenant_id: UUID) -> list[dict[str, Any]]:
    from app.charges.service import addons
    from app.client_links.prices import LEVELS, item_name
    from app.subscriptions.extras import EXTRAS

    def name(a) -> str:
        if a.key == "template":
            return item_name(f"level:{a.detail}") if a.detail in LEVELS and a.detail != "default" else "Default template"
        return "Own domain" if a.key == "own_domain" else EXTRAS[a.key].name if a.key in EXTRAS else a.key

    rows = (await addons(session, tenant_id)).values()
    return [{"name": name(a), "quantity": a.quantity, "until": a.paid_until if a.next_quantity == 0 else None} for a in rows]


async def _domains_read(session: AsyncSession, tenant_id: UUID) -> list[dict[str, Any]]:
    from app.stores import expiry
    from app.tenants.models import TenantDomain

    rows = (await session.scalars(select(TenantDomain).where(TenantDomain.tenant_id == tenant_id).order_by(TenantDomain.domain))).all()
    return [
        {"id": d.id, "domain": d.domain, "verified": d.verified_at is not None, "expires_at": d.expires_at if expiry.on() else None, "source": d.expiry_source}
        for d in rows
    ]


async def client_read(session: AsyncSession, tenant: Tenant) -> ClientRead:
    from app.charges.build import balance
    from app.payments import gateway
    from app.stores.models import Store
    from app.subscriptions.models import BrandSubscription, SubscriptionPlan
    from app.subscriptions.service import in_setup, lapsed, never_paid, pause_date

    setup = await service.get_setup(session, tenant.id)
    store = await session.scalar(select(Store).where(Store.tenant_id == tenant.id))
    row = (
        await session.execute(
            select(BrandSubscription, SubscriptionPlan)
            .join(SubscriptionPlan, SubscriptionPlan.id == BrandSubscription.plan_id)
            .where(BrandSubscription.tenant_id == tenant.id)
        )
    ).first()
    sub, plan = row if row else (None, None)
    person = await session.get(Salesperson, setup.salesperson_id) if setup.salesperson_id else None
    notes = await session.scalar(
        select(func.count()).where(TeamNotification.tenant_id == tenant.id, TeamNotification.status == "OPEN")
    )
    from app.brands.models import BrandMember
    from app.merchants.models import MerchantAccount

    owner = await session.scalar(
        select(MerchantAccount)
        .join(BrandMember, BrandMember.account_id == MerchantAccount.id)
        .where(BrandMember.tenant_id == tenant.id, BrandMember.role == "OWNER", BrandMember.status == "ACTIVE")
    )
    next_payment = None
    if sub is not None and not sub.billing_exempt and plan.code != "PLATFORM" and not in_setup(sub) and not never_paid(sub):
        next_payment = sub.current_period_end
    return ClientRead(
        tenant_id=tenant.id, name=tenant.name, slug=tenant.slug, subdomain=store.subdomain if store else None,
        published=bool(store and store.published), plan_code=plan.code if plan else None,
        plan_name=plan.name if plan else None, billing_period=sub.billing_period if sub else None,
        subscription_status=sub.status if sub else None, billing_provider=sub.billing_provider if sub else None,
        billing_exempt=bool(sub and sub.billing_exempt), feature_overrides=dict(sub.feature_overrides or {}) if sub else {},
        limit_overrides=dict(sub.limit_overrides or {}) if sub else {},
        in_setup=in_setup(sub),
        preview_url=preview_url(store.subdomain, tenant.id) if store and not store.published else None,
        pause_on=pause_date(sub) if sub else None, never_auto_pause=bool(sub and sub.never_auto_pause),
        paused=bool(sub and lapsed(sub)) or not tenant.is_active,
        paused_by_team=bool(sub and sub.paused_at), paused_reason=sub.paused_reason if sub else None,
        next_payment_at=next_payment, razorpay_connected=await gateway.public_key_id(session, tenant.id) is not None,
        salesperson_id=setup.salesperson_id, salesperson=person.name if person else None,
        commission_amount=setup.commission_amount, open_notifications=notes or 0, setup=StageRead(**_stage_read(setup)),
        owner_name=owner.name if owner else None, owner_email=owner.email if owner else None,
        owner_phone=owner.phone if owner else None, created_at=tenant.created_at, closed_at=tenant.closed_at,
        from_link=await _from_link(session, tenant.id), build_balance=await balance(session, tenant.id),
        addons=await _addons_read(session, tenant.id), domains=await _domains_read(session, tenant.id),
    )  # fmt: skip


@router.get("/platform/admin/clients", response_model=ApiResponse[list[ClientRead]], summary="Every client store")
async def list_clients(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    # Ecommee's own account (it runs ecommee.online) is not a client.
    platform_slug = get_settings().seed_tenant_slug.strip().lower()
    tenants = (
        await session.scalars(select(Tenant).where(Tenant.slug != platform_slug).order_by(Tenant.created_at.desc()))
    ).all()
    items = [await client_read(session, t) for t in tenants]
    await session.commit()
    return ok(items, message="Clients")


@router.get("/platform/admin/clients/{tenant_id}", response_model=ApiResponse[ClientRead], summary="One client store")
async def get_client(tenant_id: UUID, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    data = await client_read(session, await _tenant(session, tenant_id))
    await session.commit()
    return ok(data, message="Client")


class RemovalRead(BaseModel):
    """What "Delete client" would do: "delete" for good, "close" (records kept), or "refused"."""

    action: str
    keeps: list[str] = []
    reason: str | None = None


class RemovalConfirm(BaseModel):
    confirm_name: str = Field(min_length=1, max_length=200)


@router.get("/platform/admin/clients/{tenant_id}/removal", response_model=ApiResponse[RemovalRead], summary="What deleting this client would do")
async def removal_check(tenant_id: UUID, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    tenant = await _tenant(session, tenant_id)
    if why := await removal.protected(session, tenant):
        return ok(RemovalRead(action="refused", reason=why))
    keeps = await removal.history(session, tenant_id)
    return ok(RemovalRead(action="close" if keeps else "delete", keeps=keeps))


async def _removable(session: AsyncSession, tenant_id: UUID, typed: str) -> Tenant:
    tenant = await session.scalar(select(Tenant).where(Tenant.id == tenant_id).with_for_update())
    if tenant is None:
        raise NotFoundError("Brand not found", error_code=BrandErrorCode.NOT_FOUND)
    if why := await removal.protected(session, tenant):
        raise ConflictError(why)
    removal.check_name(tenant, typed)
    return tenant


@router.post("/platform/admin/clients/{tenant_id}/close", response_model=ApiResponse[ClientRead], summary="Close a client who left; payments and orders are kept")
async def close_client(tenant_id: UUID, data: RemovalConfirm, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    tenant = await _removable(session, tenant_id, data.confirm_name)
    await removal.close(session, tenant)
    summary = f"{tenant.name} closed: shop and dashboard shut, automatic payments stopped, records kept"
    await record_platform_action(session, tenant_id, admin.email, "client.closed", "brand", tenant_id, summary=summary, request=request)
    await record_platform_event(session, admin.email, "client.closed", "brand", str(tenant_id), summary, tenant_id=tenant_id, request=request)
    await session.commit()
    await session.refresh(tenant)
    return ok(await client_read(session, tenant), message="Client closed")


@router.post("/platform/admin/clients/{tenant_id}/delete", response_model=ApiResponse[dict], summary="Delete a client with no payments or orders, for good")
async def delete_client(tenant_id: UUID, data: RemovalConfirm, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    tenant = await _removable(session, tenant_id, data.confirm_name)
    name = tenant.name
    # Part of the same transaction: no deletion without its record, and no record without the deletion.
    await record_platform_event(
        session, admin.email, "client.deleted", "brand", str(tenant_id), f"{name} deleted for good (no payments, no orders)",
        {"name": name, "slug": tenant.slug}, tenant_id=tenant_id, request=request,
    )  # fmt: skip
    logins = await removal.delete_for_good(session, tenant)
    return ok({"name": name, "logins_removed": logins}, message=f"{name} deleted")


@router.put("/platform/admin/clients/{tenant_id}/setup", response_model=ApiResponse[ClientRead], summary="Stage, deadline, revisions, salesperson")
async def update_setup(
    tenant_id: UUID, data: SetupUpdate, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)
):
    tenant = await _tenant(session, tenant_id)
    setup = await service.get_setup(session, tenant_id, lock=True)
    changes: dict[str, Any] = {}
    invite_link: str | None = None
    if data.stage is not None and data.stage != setup.stage:
        changes["stage"] = {"from": setup.stage, "to": data.stage}
        if data.stage == m.LIVE:  # the same as the Make live button
            await go_live.make_live(session, tenant_id, confirm_unpaid=data.confirm_unpaid)
        else:
            setup = await service.set_stage(session, tenant_id, data.stage)
    for field in ("setup_deadline", "free_revisions", "revisions_used", "build_price", "note"):
        value = getattr(data, field)
        if value is not None and value != getattr(setup, field):
            changes[field] = {"from": str(getattr(setup, field)), "to": str(value)}
            setattr(setup, field, value)
    if data.clear_salesperson or data.salesperson_id is not None:
        new = None if data.clear_salesperson else data.salesperson_id
        if new is not None and await session.get(Salesperson, new) is None:
            raise NotFoundError("Salesperson not found")
        if new is not None and new != setup.salesperson_id:
            await refuse_second_finder(session, tenant_id, adding="salesperson")
        changes["salesperson_id"] = {"from": str(setup.salesperson_id), "to": str(new)}
        setup.salesperson_id = new
    if data.clear_commission or data.commission_amount is not None:
        new_amount = None if data.clear_commission else data.commission_amount
        changes["commission_amount"] = {"from": setup.commission_amount, "to": new_amount}
        setup.commission_amount = new_amount
    if changes.get("stage", {}).get("to") == m.REVIEW:
        # Tell the client: their store is ready to look over, and the first month is paid from the dashboard.
        from app.notifications.client_notices import ready_for_review

        invite_link = await ready_for_review(session, tenant_id, datetime.now(timezone.utc))
        if invite_link:
            changes["email"] = "ready-for-review sent to the owner, with a set-password link"
    if changes:
        await record_platform_event(
            session, admin.email, "client.setup_updated", "brand", str(tenant_id), f"{tenant.name}: setup updated",
            changes, tenant_id=tenant_id, request=request,
        )  # fmt: skip
    await session.commit()
    data = await client_read(session, tenant)
    data.set_password_link = invite_link
    return ok(data, message="Saved")


@router.post("/platform/admin/clients/{tenant_id}/start-building", response_model=ApiResponse[ClientRead], summary="The team has begun the build")
async def start_building(tenant_id: UUID, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    tenant = await _tenant(session, tenant_id)
    setup = await service.get_setup(session, tenant_id, lock=True)
    if setup.build_started_at is None:
        setup.build_started_at = datetime.now(timezone.utc)
        await record_platform_event(session, admin.email, "client.build_started", "brand", str(tenant_id), f"{tenant.name}: build started", {}, tenant_id=tenant_id, request=request)  # fmt: skip
    await session.commit()
    return ok(await client_read(session, tenant), message="Build started")


@router.post("/platform/admin/clients/{tenant_id}/live", response_model=ApiResponse[ClientRead], summary="Make a store live")
async def make_client_live(
    tenant_id: UUID, request: Request, admin: PlatformAdmin, data: GoLiveRequest | None = None, session: AsyncSession = Depends(get_db)
):
    """Opens the store, starts the paid period, sets the stage to Live and emails the owner."""
    tenant = await _tenant(session, tenant_id)
    unpaid = bool(data and data.confirm_unpaid)
    if await go_live.make_live(session, tenant_id, confirm_unpaid=unpaid):
        await record_platform_event(session, admin.email, "client.live", "brand", str(tenant_id), f"{tenant.name} made live", {"confirmed_unpaid": unpaid}, tenant_id=tenant_id, request=request)  # fmt: skip
    await session.commit()
    return ok(await client_read(session, tenant), message="Store is live")


@router.put("/platform/admin/clients/{tenant_id}/late-payment", response_model=ApiResponse[ClientRead], summary="Extra days, or never pause by itself")
async def update_late_payment(
    tenant_id: UUID, data: LatePaymentUpdate, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)
):
    from app.subscriptions.service import pause_date

    tenant = await _tenant(session, tenant_id)
    sub = await _subscription(session, tenant_id)
    changes: dict[str, Any] = {}
    if data.never_auto_pause is not None and data.never_auto_pause != sub.never_auto_pause:
        changes["never_auto_pause"] = {"from": sub.never_auto_pause, "to": data.never_auto_pause}
        sub.never_auto_pause = data.never_auto_pause
    if data.extra_days is not None:
        date = pause_date(sub)
        if date is None:
            raise ValidationError("This store doesn't pause by itself, so it needs no extra days.")
        until = max(date, datetime.now(timezone.utc)) + timedelta(days=data.extra_days)
        changes["grace_until"] = {"from": str(sub.grace_until), "to": str(until), "days": data.extra_days}
        sub.grace_until = until
    if changes:
        await record_platform_event(session, admin.email, "client.late_payment", "brand", str(tenant_id), f"{tenant.name}: late payment settings changed", changes, tenant_id=tenant_id, request=request)  # fmt: skip
    await session.commit()
    return ok(await client_read(session, tenant), message="Saved")


@router.post("/platform/admin/clients/{tenant_id}/pause", response_model=ApiResponse[ClientRead], summary="Pause a store (storefront only)")
async def pause_client(
    tenant_id: UUID, data: PauseRequest, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)
):
    tenant = await _tenant(session, tenant_id)
    sub = await _subscription(session, tenant_id)
    if sub.billing_exempt:
        raise ValidationError("This store is exempt from billing and is never paused.")
    sub.paused_at, sub.paused_reason = datetime.now(timezone.utc), data.reason
    await record_platform_action(session, tenant_id, admin.email, "brand.paused", "brand", tenant_id, summary=f"Paused: {data.reason}", request=request)
    await record_platform_event(session, admin.email, "client.paused", "brand", str(tenant_id), f"{tenant.name} paused", {"reason": data.reason}, tenant_id=tenant_id, request=request)  # fmt: skip
    await session.commit()
    return ok(await client_read(session, tenant), message="Store paused: the storefront shows 'temporarily unavailable'")


@router.post("/platform/admin/clients/{tenant_id}/unpause", response_model=ApiResponse[ClientRead], summary="Unpause a store")
async def unpause_client(tenant_id: UUID, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    tenant = await _tenant(session, tenant_id)
    sub = await _subscription(session, tenant_id)
    sub.paused_at, sub.paused_reason = None, None
    await record_platform_action(session, tenant_id, admin.email, "brand.unpaused", "brand", tenant_id, summary="Unpaused", request=request)
    await record_platform_event(session, admin.email, "client.unpaused", "brand", str(tenant_id), f"{tenant.name} unpaused", {}, tenant_id=tenant_id, request=request)  # fmt: skip
    await session.commit()
    return ok(await client_read(session, tenant), message="Store unpaused")


@router.put("/platform/admin/clients/{tenant_id}/overrides", response_model=ApiResponse[ClientRead], summary="Exempt flag and per-store feature switches")
async def update_overrides(
    tenant_id: UUID, data: OverridesUpdate, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)
):
    tenant = await _tenant(session, tenant_id)
    sub = await _subscription(session, tenant_id)
    changes = {
        "billing_exempt": {"from": sub.billing_exempt, "to": data.billing_exempt},
        "feature_overrides": {"from": sub.feature_overrides, "to": data.feature_overrides},
    }
    sub.billing_exempt, sub.feature_overrides = data.billing_exempt, data.feature_overrides
    if data.limit_overrides is not None:
        changes["limit_overrides"] = {"from": sub.limit_overrides, "to": data.limit_overrides}
        sub.limit_overrides = data.limit_overrides
    await record_platform_event(session, admin.email, "client.overrides", "brand", str(tenant_id), f"{tenant.name}: overrides changed", changes, tenant_id=tenant_id, request=request)  # fmt: skip
    await session.commit()
    return ok(await client_read(session, tenant), message="Saved")


@router.put("/platform/admin/clients/{tenant_id}/razorpay", response_model=ApiResponse[dict], summary="Enter a client's Razorpay keys (team only)")
async def set_client_razorpay(
    tenant_id: UUID, data: RazorpayKeys, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)
):
    from app.payments import gateway

    tenant = await _tenant(session, tenant_id)
    await gateway.save_account(
        session, tenant_id, key_id=data.key_id, key_secret=data.key_secret, webhook_secret=data.webhook_secret,
        is_enabled=data.is_enabled, user_id=None,
    )  # fmt: skip
    await record_platform_event(session, admin.email, "client.razorpay_keys", "brand", str(tenant_id), f"{tenant.name}: Razorpay keys entered by the team", {"key_id": data.key_id}, tenant_id=tenant_id, request=request)  # fmt: skip
    await session.commit()
    from app.payments.gateway_router import webhook_url

    return ok({"connected": True, "webhook_url": webhook_url(tenant_id)}, message="Razorpay connected")


@router.get("/platform/admin/clients/{tenant_id}/change-requests", response_model=ApiResponse[list[ChangeRequestRead]], summary="A client's change requests")
async def client_change_requests(tenant_id: UUID, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    rows = (
        await session.scalars(select(ChangeRequest).where(ChangeRequest.tenant_id == tenant_id).order_by(ChangeRequest.created_at.desc()))
    ).all()
    return ok([_change_read(c) for c in rows], message="Change requests")


@router.put("/platform/admin/change-requests/{change_id}", response_model=ApiResponse[ChangeRequestRead], summary="Update a change request")
async def update_change_request(
    change_id: UUID, data: ChangeRequestUpdate, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)
):
    change = await session.get(ChangeRequest, change_id)
    if change is None:
        raise NotFoundError("Change request not found")
    if data.status is not None:
        change.status = data.status
        change.resolved_at = datetime.now(timezone.utc) if data.status != m.CHANGE_OPEN else None
    if data.charged is not None:
        change.charged = data.charged
    if data.quote_amount is not None:
        change.quote_amount = data.quote_amount
    await record_platform_event(session, admin.email, "client.change_request", "change_request", str(change.id), "Change request updated", data.model_dump(exclude_none=True), tenant_id=change.tenant_id, request=request)  # fmt: skip
    await session.commit()
    return ok(_change_read(change), message="Saved")


@router.get("/platform/admin/notifications", response_model=ApiResponse[list[NotificationRead]], summary="The team's inbox")
async def list_notifications(
    admin: PlatformAdmin, status: Annotated[str, Query(pattern="^(OPEN|DONE|ALL)$")] = "OPEN", session: AsyncSession = Depends(get_db)
):
    query = select(TeamNotification, Tenant.name).outerjoin(Tenant, Tenant.id == TeamNotification.tenant_id)
    if status != "ALL":
        query = query.where(TeamNotification.status == status)
    rows = (await session.execute(query.order_by(TeamNotification.created_at.desc()).limit(300))).all()
    return ok(
        [
            NotificationRead(
                id=n.id, tenant_id=n.tenant_id, client=name, kind=n.kind, kind_label=m.NOTE_LABELS.get(n.kind, n.kind),
                title=n.title, body=n.body, status=n.status, created_at=n.created_at, resolved_at=n.resolved_at,
                resolved_by=n.resolved_by,
            )  # fmt: skip
            for n, name in rows
        ],
        message="Notifications",
    )


@router.post("/platform/admin/notifications/{note_id}/done", response_model=ApiResponse[dict], summary="Mark an inbox item done")
async def notification_done(note_id: UUID, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    note = await session.get(TeamNotification, note_id)
    if note is None:
        raise NotFoundError("Notification not found")
    note.status, note.resolved_at, note.resolved_by = "DONE", datetime.now(timezone.utc), admin.email
    await session.commit()
    return ok({"id": str(note.id), "status": note.status}, message="Done")


_PERSON_FIELDS = ("city", "address", "upi_id", "bank_holder_name", "bank_ifsc", "notes", "commission_amount")


def _bank_account(p: Salesperson) -> str | None:
    from app.core.secret_box import SecretUnreadable, decrypt

    if not p.bank_account_encrypted:
        return None
    try:
        return decrypt(p.bank_account_encrypted)
    except SecretUnreadable:
        return None


def _person_read(p: Salesperson, clients: int) -> SalespersonRead:
    return SalespersonRead(
        id=p.id, name=p.name, phone=p.phone, email=p.email, is_active=p.is_active, clients=clients, has_login=p.account_id is not None,
        bank_account_number=_bank_account(p), **{f: getattr(p, f) for f in _PERSON_FIELDS},
    )  # fmt: skip


def _apply_person(p: Salesperson, data: SalespersonWrite) -> None:
    from app.core.secret_box import encrypt

    p.name, p.phone, p.email, p.is_active = data.name.strip(), data.phone, data.email, data.is_active
    for f in _PERSON_FIELDS:
        setattr(p, f, getattr(data, f))
    if data.bank_account_number != _bank_account(p):
        p.bank_account_encrypted = encrypt(data.bank_account_number) if data.bank_account_number else None


def _audit_person(data: SalespersonWrite) -> dict[str, Any]:
    """What the audit log keeps: never the bank account number, only its last 4 digits."""
    out = data.model_dump(exclude={"bank_account_number"})
    out["bank_account"] = f"****{data.bank_account_number[-4:]}" if data.bank_account_number else None
    return out


async def _email_free(session: AsyncSession, email: str | None, person_id: UUID | None = None) -> None:
    if email is None:
        return
    taken = await session.scalar(select(Salesperson.id).where(Salesperson.email == email))
    if taken is not None and taken != person_id:
        raise ConflictError("Another salesperson already has this email.")


@router.get("/platform/admin/salespeople", response_model=ApiResponse[list[SalespersonRead]], summary="Salespeople")
async def list_salespeople(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    counts = dict(
        (await session.execute(select(StoreSetup.salesperson_id, func.count()).group_by(StoreSetup.salesperson_id))).all()
    )
    people = (await session.scalars(select(Salesperson).order_by(Salesperson.name))).all()
    return ok([_person_read(p, counts.get(p.id, 0)) for p in people], message="Salespeople")


@router.post("/platform/admin/salespeople", response_model=ApiResponse[SalespersonRead], status_code=201, summary="Add a salesperson")
async def add_salesperson(data: SalespersonWrite, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    await _email_free(session, data.email)
    person = Salesperson(name=data.name.strip())
    _apply_person(person, data)
    session.add(person)
    await session.flush()
    await record_platform_event(session, admin.email, "salesperson.added", "salesperson", str(person.id), f"Salesperson {person.name} added", _audit_person(data))  # fmt: skip
    await session.commit()
    return ok(_person_read(person, 0), message="Salesperson added")


@router.put("/platform/admin/salespeople/{person_id}", response_model=ApiResponse[SalespersonRead], summary="Edit a salesperson")
async def edit_salesperson(person_id: UUID, data: SalespersonWrite, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    person = await session.get(Salesperson, person_id)
    if person is None:
        raise NotFoundError("Salesperson not found")
    await _email_free(session, data.email, person.id)
    if person.account_id is not None and data.email != person.email:
        # The login belongs to the old address: a new email needs a new login link.
        person.account_id = None
    _apply_person(person, data)
    clients = await session.scalar(select(func.count()).where(StoreSetup.salesperson_id == person_id))
    await record_platform_event(session, admin.email, "salesperson.edited", "salesperson", str(person.id), f"Salesperson {person.name} edited", _audit_person(data))  # fmt: skip
    await session.commit()
    return ok(_person_read(person, clients or 0), message="Saved")


@router.get("/platform/admin/salespeople/{person_id}", response_model=ApiResponse[SalesOverview], summary="A salesperson's clients and commission")
async def salesperson_detail(person_id: UUID, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    person = await session.get(Salesperson, person_id)
    if person is None:
        raise NotFoundError("Salesperson not found")
    overview = await _sales_overview(session, person)
    await session.commit()
    return ok(overview, message="Salesperson")


@router.post("/platform/admin/salespeople/{person_id}/login", response_model=ApiResponse[SalesLoginRead], summary="Give a salesperson a dashboard login")
async def salesperson_login(person_id: UUID, admin: PlatformAdmin, request: Request, session: AsyncSession = Depends(get_db)):
    """Links (or makes) the dashboard account for the salesperson's email, and emails a one-time set-password link."""
    import secrets

    from app.auth.security import hash_password
    from app.merchants.models import MerchantAccount
    from app.notifications import email as mail
    from app.notifications.password_reset import set_password_link

    person = await session.get(Salesperson, person_id)
    if person is None:
        raise NotFoundError("Salesperson not found")
    if not person.email:
        raise ValidationError("Add the salesperson's email first.", details=[{"field": "email", "message": "Required"}])
    if not person.is_active:
        raise ValidationError("Turn the salesperson on first.")
    account = await session.scalar(select(MerchantAccount).where(MerchantAccount.email == person.email))
    if account is not None and account.is_platform_admin:
        raise ValidationError("That email belongs to a super admin. Use another email for the salesperson.")
    if account is None:
        # A random password nobody is told: they choose their own from the link.
        account = MerchantAccount(
            email=person.email, name=person.name, phone=person.phone, password_hash=await hash_password(secrets.token_urlsafe(32))
        )
        session.add(account)
        await session.flush()
    person.account_id = account.id
    link = set_password_link(session, account)
    console = get_settings().console_base_url
    paragraphs = [
        f"Hi {person.name},",
        "You now have your own Ecommee sales dashboard: your clients, where each store is, and the commission you have earned.",
        f"Your dashboard: {console}/sales",
        f"Sign in with this email address: {person.email}. Choose your password with the button below (the link works once, for 7 days). "
        "You can change it later from your dashboard, under Profile.",
    ]
    await mail.enqueue(
        session, kind="salesperson-invite", dedupe_key=f"salesperson-invite:{person.id}:{datetime.now(timezone.utc):%Y%m%d%H%M%S}",
        to=person.email, subject="Your Ecommee sales dashboard", text="\n\n".join(paragraphs + [link]),
        html_body=mail.ecommee_html("Your sales dashboard", paragraphs, ("Choose your password", link)),
    )  # fmt: skip
    await record_platform_event(
        session, admin.email, "salesperson.login", "salesperson", str(person.id), f"Dashboard login sent to {person.name}", {"email": person.email}
    )  # fmt: skip
    await session.commit()
    return ok(SalesLoginRead(email=person.email, set_password_link=link), message="Login sent")


class ClientAssign(BaseModel):
    tenant_id: UUID


async def _person(session: AsyncSession, person_id: UUID) -> Salesperson:
    person = await session.get(Salesperson, person_id)
    if person is None:
        raise NotFoundError("Salesperson not found")
    return person


@router.post("/platform/admin/salespeople/{person_id}/clients", response_model=ApiResponse[SalesOverview], summary="Make a client this salesperson's")
async def assign_client(person_id: UUID, data: ClientAssign, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    """Moves the client from any other salesperson; the client's own commission amount stays."""
    person = await _person(session, person_id)
    tenant = await _tenant(session, data.tenant_id)
    setup = await service.get_setup(session, tenant.id, lock=True)
    if setup.salesperson_id != person.id:
        await refuse_second_finder(session, tenant.id, adding="salesperson")
        before = setup.salesperson_id
        setup.salesperson_id = person.id
        await record_platform_event(
            session, admin.email, "client.setup_updated", "brand", str(tenant.id), f"{tenant.name}: salesperson set to {person.name}",
            {"salesperson_id": {"from": str(before), "to": str(person.id)}}, tenant_id=tenant.id, request=request,
        )  # fmt: skip
    await session.flush()
    overview = await _sales_overview(session, person)
    await session.commit()
    return ok(overview, message=f"{tenant.name} is now {person.name}'s client")


@router.delete("/platform/admin/salespeople/{person_id}/clients/{tenant_id}", response_model=ApiResponse[SalesOverview], summary="Take a client off this salesperson")
async def unassign_client(person_id: UUID, tenant_id: UUID, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    person = await _person(session, person_id)
    tenant = await _tenant(session, tenant_id)
    setup = await service.get_setup(session, tenant.id, lock=True)
    if setup.salesperson_id != person.id:
        raise NotFoundError(f"{tenant.name} is not {person.name}'s client")
    setup.salesperson_id = None
    await record_platform_event(
        session, admin.email, "client.setup_updated", "brand", str(tenant.id), f"{tenant.name}: salesperson {person.name} removed",
        {"salesperson_id": {"from": str(person.id), "to": "None"}}, tenant_id=tenant.id, request=request,
    )  # fmt: skip
    await session.flush()
    overview = await _sales_overview(session, person)
    await session.commit()
    return ok(overview, message="Client removed")


@router.delete("/platform/admin/salespeople/{person_id}", response_model=ApiResponse[None], summary="Remove a salesperson")
async def delete_salesperson(person_id: UUID, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    """Their clients stay, with no salesperson (so no commission from now on). Their sign-in account is kept but sees no sales dashboard."""
    from sqlalchemy import update

    person = await _person(session, person_id)
    clients = (await session.scalars(select(StoreSetup.tenant_id).where(StoreSetup.salesperson_id == person.id))).all()
    await session.execute(update(StoreSetup).where(StoreSetup.salesperson_id == person.id).values(salesperson_id=None))
    await record_platform_event(
        session, admin.email, "salesperson.deleted", "salesperson", str(person.id), f"Salesperson {person.name} removed",
        {"name": person.name, "email": person.email, "phone": person.phone, "clients": [str(c) for c in clients]}, request=request,
    )  # fmt: skip
    await session.delete(person)
    await session.commit()
    return ok(None, message="Salesperson removed")


@router.get("/sales/me", response_model=ApiResponse[SalesOverview], summary="The signed-in salesperson's clients and commission")
async def my_sales(account: CurrentAccount, session: AsyncSession = Depends(get_db)):
    person = await session.scalar(select(Salesperson).where(Salesperson.account_id == account.id))
    if person is None or not person.is_active:
        raise NotFoundError("You are not set up as a salesperson.")
    overview = await _sales_overview(session, person)
    await session.commit()
    return ok(overview, message="Your sales")


async def _sales_overview(session: AsyncSession, person: Salesperson) -> SalesOverview:
    from app.stores.models import Store
    from app.stores.service import store_url
    from app.subscriptions.entitlements import platform_settings

    from app.subscriptions.models import PlanPayment

    default = (await platform_settings(session)).default_commission
    first = select(PlanPayment.tenant_id, func.min(PlanPayment.paid_at).label("first_paid")).group_by(PlanPayment.tenant_id).subquery()
    rows = (
        await session.execute(
            select(StoreSetup, Tenant.name, Store, first.c.first_paid)
            .join(Tenant, Tenant.id == StoreSetup.tenant_id)
            .outerjoin(Store, Store.tenant_id == StoreSetup.tenant_id)
            .outerjoin(first, first.c.tenant_id == StoreSetup.tenant_id)
            .where(StoreSetup.salesperson_id == person.id)
            .order_by(Tenant.name)
        )
    ).all()
    clients = [
        SalesClientRead(
            tenant_id=setup.tenant_id, name=name, store_url=store_url(store) if store is not None else None, stage=setup.stage,
            first_paid_at=first_paid,
            commission_until=service._add_months(first_paid, service.COMMISSION_MONTHS) if first_paid else None,
            commission=service.commission_for(setup, person, default), commission_on_hold=setup.commission_on_hold,
        )  # fmt: skip
        for setup, name, store, first_paid in rows
    ]
    today = datetime.now(service.IST)
    months: list[SalesMonthRead] = []
    this_month: list[CommissionLineRead] = []
    for back in range(6):
        y, mo = today.year, today.month - back
        while mo < 1:
            y, mo = y - 1, mo + 12
        key = f"{y:04d}-{mo:02d}"
        mine = [line for line in await service.commission_report(session, key) if line.salesperson_id == person.id]
        months.append(SalesMonthRead(month=key, payments=len(mine), total=sum(line.commission for line in mine)))
        if back == 0:
            this_month = [CommissionLineRead(**line.__dict__) for line in mine]
    return SalesOverview(
        id=person.id, name=person.name, email=person.email, phone=person.phone, is_active=person.is_active, city=person.city, clients=clients,
        months=months, this_month=this_month, total_this_month=months[0].total, can_create_links=person.can_create_links and person.is_active,
    )  # fmt: skip


@router.get("/platform/admin/commissions", response_model=ApiResponse[CommissionReport], summary="Salesperson commissions for a month")
async def commissions(
    admin: PlatformAdmin, month: Annotated[str, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")], session: AsyncSession = Depends(get_db)
):
    from app.subscriptions.entitlements import platform_settings

    lines = await service.commission_report(session, month)
    totals: dict[UUID, dict[str, Any]] = {}
    for line in lines:
        t = totals.setdefault(line.salesperson_id, {"salesperson_id": str(line.salesperson_id), "salesperson": line.salesperson, "payments": 0, "total": 0})
        t["payments"] += 1
        t["total"] += line.commission
    default = (await platform_settings(session)).default_commission
    await session.commit()
    return ok(
        CommissionReport(
            month=month, default_commission=default, totals=list(totals.values()),
            lines=[CommissionLineRead(**line.__dict__) for line in lines], total=sum(line.commission for line in lines),
        ),  # fmt: skip
        message="Commissions",
    )


# --------------------------------------------------------------- emails


class SentEmailRead(BaseModel):
    """One email in the outbox, for the team: never its body (password links are secrets)."""

    id: UUID
    tenant_id: UUID | None
    client: str | None
    kind: str
    subject: str
    to_address: str
    status: str
    attempts: int
    created_at: datetime
    sent_at: datetime | None
    last_error: str | None


@router.get("/platform/admin/emails", response_model=ApiResponse[list[SentEmailRead]], summary="Emails sent (or waiting) to clients")
async def list_emails(
    admin: PlatformAdmin,
    tenant_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    session: AsyncSession = Depends(get_db),
):
    from app.notifications.models import OutboxEmail

    query = (
        select(OutboxEmail, Tenant.name)
        .outerjoin(Tenant, Tenant.id == OutboxEmail.tenant_id)
        .order_by(OutboxEmail.created_at.desc())
        .limit(limit)
    )
    if tenant_id is not None:
        query = query.where(OutboxEmail.tenant_id == tenant_id)
    rows = (await session.execute(query)).all()
    return ok(
        [
            SentEmailRead(
                id=e.id, tenant_id=e.tenant_id, client=name, kind=e.kind, subject=e.subject, to_address=e.to_address,
                status=e.status, attempts=e.attempts, created_at=e.created_at, sent_at=e.sent_at,
                last_error=(e.last_error or "")[:200] or None,
            )  # fmt: skip
            for e, name in rows
        ],
        message="Emails",
    )
