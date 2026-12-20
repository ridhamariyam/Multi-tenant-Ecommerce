"""Lifecycle API: the merchant's view of its store's progress and requests, and
the Ecommee team's client list, inbox, overrides, salespeople and commissions."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_platform_action
from app.brands.dependencies import BrandManager
from app.core.config import get_settings
from app.core.database import get_db
from app.core.error_codes import BrandErrorCode
from app.core.exceptions import NotFoundError, ValidationError
from app.core.responses import ApiResponse, ok
from app.lifecycle import models as m
from app.lifecycle import service
from app.lifecycle.models import ChangeRequest, Salesperson, StoreSetup, TeamNotification
from app.lifecycle.preview import make_token
from app.merchants.dependencies import PlatformAdmin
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
    in_setup: bool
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
    # Who to contact: the brand owner's account (empty for a store with no owner).
    owner_name: str | None = None
    owner_email: str | None = None
    owner_phone: str | None = None
    created_at: datetime | None = None
    # Only right after a move to Review: the one-time set-password link that was emailed, to send on WhatsApp too.
    set_password_link: str | None = None


class SetupUpdate(BaseModel):
    stage: str | None = None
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


class PauseRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


class OverridesUpdate(BaseModel):
    billing_exempt: bool
    feature_overrides: dict[str, bool]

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
    is_active: bool = True


class SalespersonRead(SalespersonWrite):
    id: UUID
    clients: int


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
    return {
        "stage": setup.stage,
        "stage_label": m.STAGE_LABELS[setup.stage],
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
    from app.subscriptions.constants import SUPPORT_WHATSAPP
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


async def client_read(session: AsyncSession, tenant: Tenant) -> ClientRead:
    from app.payments import gateway
    from app.stores.models import Store
    from app.subscriptions.models import BrandSubscription, SubscriptionPlan
    from app.subscriptions.service import in_setup, lapsed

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
    if sub is not None and not sub.billing_exempt and plan.code != "PLATFORM" and not in_setup(sub):
        next_payment = sub.current_period_end
    return ClientRead(
        tenant_id=tenant.id, name=tenant.name, slug=tenant.slug, subdomain=store.subdomain if store else None,
        published=bool(store and store.published), plan_code=plan.code if plan else None,
        plan_name=plan.name if plan else None, billing_period=sub.billing_period if sub else None,
        subscription_status=sub.status if sub else None, billing_provider=sub.billing_provider if sub else None,
        billing_exempt=bool(sub and sub.billing_exempt), feature_overrides=dict(sub.feature_overrides or {}) if sub else {},
        in_setup=in_setup(sub), paused=bool(sub and lapsed(sub)) or not tenant.is_active,
        paused_by_team=bool(sub and sub.paused_at), paused_reason=sub.paused_reason if sub else None,
        next_payment_at=next_payment, razorpay_connected=await gateway.public_key_id(session, tenant.id) is not None,
        salesperson_id=setup.salesperson_id, salesperson=person.name if person else None,
        commission_amount=setup.commission_amount, open_notifications=notes or 0, setup=StageRead(**_stage_read(setup)),
        owner_name=owner.name if owner else None, owner_email=owner.email if owner else None,
        owner_phone=owner.phone if owner else None, created_at=tenant.created_at,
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


@router.get("/platform/admin/salespeople", response_model=ApiResponse[list[SalespersonRead]], summary="Salespeople")
async def list_salespeople(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    counts = dict(
        (await session.execute(select(StoreSetup.salesperson_id, func.count()).group_by(StoreSetup.salesperson_id))).all()
    )
    people = (await session.scalars(select(Salesperson).order_by(Salesperson.name))).all()
    return ok(
        [SalespersonRead(id=p.id, name=p.name, phone=p.phone, is_active=p.is_active, clients=counts.get(p.id, 0)) for p in people],
        message="Salespeople",
    )


@router.post("/platform/admin/salespeople", response_model=ApiResponse[SalespersonRead], status_code=201, summary="Add a salesperson")
async def add_salesperson(data: SalespersonWrite, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    person = Salesperson(name=data.name.strip(), phone=data.phone, is_active=data.is_active)
    session.add(person)
    await session.flush()
    await record_platform_event(session, admin.email, "salesperson.added", "salesperson", str(person.id), f"Salesperson {person.name} added", data.model_dump())  # fmt: skip
    await session.commit()
    return ok(SalespersonRead(id=person.id, clients=0, **data.model_dump()), message="Salesperson added")


@router.put("/platform/admin/salespeople/{person_id}", response_model=ApiResponse[SalespersonRead], summary="Edit a salesperson")
async def edit_salesperson(person_id: UUID, data: SalespersonWrite, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    person = await session.get(Salesperson, person_id)
    if person is None:
        raise NotFoundError("Salesperson not found")
    person.name, person.phone, person.is_active = data.name.strip(), data.phone, data.is_active
    clients = await session.scalar(select(func.count()).where(StoreSetup.salesperson_id == person_id))
    await record_platform_event(session, admin.email, "salesperson.edited", "salesperson", str(person.id), f"Salesperson {person.name} edited", data.model_dump())  # fmt: skip
    await session.commit()
    return ok(SalespersonRead(id=person.id, clients=clients or 0, **data.model_dump()), message="Saved")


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
