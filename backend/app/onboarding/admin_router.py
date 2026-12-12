"""The platform team's side of sign-up: review, set up, make live, ask for changes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.brands.models import BrandMember
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.core.responses import ApiResponse, ok
from app.merchants.dependencies import PlatformAdmin
from app.merchants.models import MerchantAccount
from app.notifications import email
from app.onboarding import rules, setup
from app.onboarding.models import CHANGES_REQUESTED, LIVE, STATUSES, SUBMITTED, StoreApplication
from app.onboarding.schemas import ApplicationDetail, ApplicationRow, ApplicationsSummary, ChangesRequest
from app.stores.models import Store
from app.subscriptions.audit import record_platform_event
from app.subscriptions.constants import SubscriptionStatus
from app.subscriptions.models import BrandSubscription, PlanPayment
from app.tenants.models import Tenant

router = APIRouter(prefix="/platform/admin/applications", tags=["Platform Admin"])


async def _paid(session: AsyncSession, tenant_id: UUID) -> bool:
    payments = await session.scalar(select(func.count()).select_from(PlanPayment).where(PlanPayment.tenant_id == tenant_id))
    if payments:
        return True
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id))
    return bool(sub and sub.billing_provider == "razorpay" and sub.status == SubscriptionStatus.ACTIVE.value)


async def _row(session: AsyncSession, app: StoreApplication) -> ApplicationRow:
    tenant = await session.get(Tenant, app.tenant_id)
    store = await session.scalar(select(Store).where(Store.tenant_id == app.tenant_id))
    owner = await session.scalar(
        select(MerchantAccount).join(BrandMember, BrandMember.account_id == MerchantAccount.id)
        .where(BrandMember.tenant_id == app.tenant_id, BrandMember.role == "OWNER")
    )  # fmt: skip
    return ApplicationRow(
        brand_id=app.tenant_id, brand_name=tenant.name, subdomain=store.subdomain if store else None,
        owner_name=owner.name if owner else None, owner_email=owner.email if owner else None,
        owner_phone=owner.phone if owner else None, status=app.status, plan_code=app.plan_code,
        billing_period=app.billing_period, paid=await _paid(session, app.tenant_id),
        submitted_at=app.submitted_at, live_at=app.live_at,
    )  # fmt: skip


async def _detail(session: AsyncSession, app: StoreApplication) -> ApplicationDetail:
    row = await _row(session, app)
    return ApplicationDetail(
        **row.model_dump(), answers=app.answers or {}, review_note=app.review_note, set_up_at=app.set_up_at,
        missing=rules.missing(app.answers or {}, app.plan_code),
    )


async def _get(session: AsyncSession, brand_id: UUID) -> StoreApplication:
    app = await session.scalar(select(StoreApplication).where(StoreApplication.tenant_id == brand_id).with_for_update())
    if app is None:
        raise NotFoundError("This brand did not sign up on ecommee.online.")
    return app


async def _tell_owner(session: AsyncSession, row: ApplicationRow, kind: str, subject: str, paragraphs: list[str], key: str) -> None:
    if not row.owner_email:
        return
    console = get_settings().console_base_url
    await email.enqueue(
        session, kind=kind, dedupe_key=f"{kind}:{row.brand_id}:{key}", to=row.owner_email, subject=subject,
        text="\n\n".join(paragraphs), html_body=email.simple_html(subject, paragraphs, ("Open your console", f"{console}/")),
        tenant_id=row.brand_id,
    )  # fmt: skip


@router.get("/summary", response_model=ApiResponse[ApplicationsSummary], summary="Sign-ups at a glance")
async def summary(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    waiting = await session.scalar(select(func.count()).select_from(StoreApplication).where(StoreApplication.status == SUBMITTED))
    live = await session.scalar(
        select(func.count()).select_from(StoreApplication)
        .where(StoreApplication.status == LIVE, StoreApplication.live_at >= now - timedelta(days=7))
    )  # fmt: skip
    revenue = await session.scalar(select(func.coalesce(func.sum(PlanPayment.amount), 0)).where(PlanPayment.paid_at >= month_start))
    return ok(ApplicationsSummary(waiting=waiting or 0, live_last_7_days=live or 0, revenue_this_month=int(revenue or 0)), message="Summary")


@router.get("", response_model=ApiResponse[list[ApplicationRow]], summary="Every sign-up, newest first")
async def list_applications(admin: PlatformAdmin, status: str | None = None, session: AsyncSession = Depends(get_db)):
    query = select(StoreApplication).order_by(StoreApplication.created_at.desc())
    if status in STATUSES:
        query = query.where(StoreApplication.status == status)
    return ok([await _row(session, a) for a in (await session.scalars(query)).all()], message="Applications")


@router.get("/{brand_id}", response_model=ApiResponse[ApplicationDetail], summary="One sign-up with every answer")
async def get_application(brand_id: UUID, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    return ok(await _detail(session, await _get(session, brand_id)), message="Application")


@router.post("/{brand_id}/setup", response_model=ApiResponse[ApplicationDetail], summary="Fill the store from the answers")
async def set_up_store(brand_id: UUID, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    app = await _get(session, brand_id)
    tenant = await session.get(Tenant, brand_id)
    await setup.apply(session, tenant, app)
    await record_platform_event(session, admin.email, "application.set_up", "brand", str(brand_id),
                                f"Store {tenant.name} set up from its sign-up", tenant_id=brand_id, request=request)  # fmt: skip
    await session.commit()
    return ok(await _detail(session, await _get(session, brand_id)), message="Store set up")


@router.post("/{brand_id}/live", response_model=ApiResponse[ApplicationDetail], summary="Publish the store and tell the owner")
async def make_live(brand_id: UUID, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    app = await _get(session, brand_id)
    if app.status == LIVE:
        raise ConflictError("This store is already live.")
    now = datetime.now(timezone.utc)
    store = await session.scalar(select(Store).where(Store.tenant_id == brand_id))
    if store is not None and not store.published:
        store.published, store.published_at = True, now
    app.status, app.live_at, app.review_note = LIVE, now, None
    row = await _row(session, app)
    address = f"https://{row.subdomain}.{get_settings().platform_root_domain}" if row.subdomain else None
    await _tell_owner(session, row, "application-live", f"{row.brand_name} is live",
                      [f"Good news: {row.brand_name} is live.", *( [f"Your store: {address}"] if address else []),
                       "Sign in to your console to add more products and manage orders."], "live")  # fmt: skip
    await record_platform_event(session, admin.email, "application.live", "brand", str(brand_id),
                                f"Store {row.brand_name} made live", tenant_id=brand_id, request=request)  # fmt: skip
    await session.commit()
    return ok(await _detail(session, app), message="Store is live")


@router.post("/{brand_id}/changes", response_model=ApiResponse[ApplicationDetail], summary="Ask the client to change something")
async def ask_for_changes(brand_id: UUID, data: ChangesRequest, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    app = await _get(session, brand_id)
    if app.status == LIVE:
        raise ConflictError("This store is already live.")
    app.status, app.review_note = CHANGES_REQUESTED, data.note.strip()
    row = await _row(session, app)
    await _tell_owner(session, row, "application-changes", f"{row.brand_name}: a few changes needed",
                      [f"Thanks for signing up {row.brand_name}. Before we make your store live, please change this:",
                       data.note.strip(), "Sign in to your console, update your details and send them again."],
                      datetime.now(timezone.utc).isoformat())  # fmt: skip
    await record_platform_event(session, admin.email, "application.changes", "brand", str(brand_id),
                                f"Changes asked for {row.brand_name}", {"note": data.note.strip()}, tenant_id=brand_id, request=request)  # fmt: skip
    await session.commit()
    return ok(await _detail(session, app), message="Changes asked")
