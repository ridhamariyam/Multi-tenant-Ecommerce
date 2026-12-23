"""Platform administration of brands: oversight, suspension, domain approval."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.brands.constants import MemberStatus
from app.brands.models import BrandMember
from app.brands.schemas import BrandRead, BrandRegister, LowerEmail
from app.stores.models import SUBDOMAIN_PATTERN
from app.core.config import get_settings
from app.core.database import get_db
from app.core.error_codes import BrandErrorCode, StoreErrorCode
from app.core.exceptions import NotFoundError
from app.core.pagination import PageParams
from app.core.responses import ApiResponse, ok, paginated
from app.audit.service import record_platform_action
from app.merchants.dependencies import PlatformAdmin
from app.merchants.models import MerchantAccount
from app.stores.dns_check import check_ownership
from app.stores.models import Store
from app.stores.schemas import DomainCheckRead, DomainRead, StoreRead
from app.stores.service import domain_check_read, domain_read, store_read
from app.tenants.constants import BrandStatus
from app.tenants.models import Tenant, TenantDomain
from app.client_links.prices import LEVELS, level_of
from app.themes.registry import REGISTRY
from app.themes.schemas import Template

router = APIRouter(prefix="/platform/admin", tags=["Platform Admin"])


class PlatformBrandRead(BaseModel):
    brand: BrandRead
    store: StoreRead | None
    member_count: int
    suspended_at: datetime | None
    suspension_reason: str | None
    plan_code: str | None = None
    subscription_status: str | None = None


class BrandQuery(PageParams):
    search: str | None = Field(default=None, max_length=100)
    status: BrandStatus | None = None


class AssignTemplate(BaseModel):
    template: Template


class TemplateRead(BaseModel):
    key: str
    name: str
    description: str
    in_gallery: bool
    every_plan: bool
    # The template level it belongs to: Default, Classic, Premium or Pro template.
    level: str


class SuspendBrand(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class ClientStoreCreate(BaseModel):
    """A store the platform team sets up for a client who paid offline."""

    owner_name: str = Field(min_length=1, max_length=150)
    owner_email: LowerEmail
    owner_phone: str | None = Field(default=None, max_length=20)
    store_name: str = Field(min_length=1, max_length=150)
    subdomain: str = Field(min_length=2, max_length=63, pattern=SUBDOMAIN_PATTERN)
    description: str | None = Field(default=None, max_length=2000)
    support_phone: str | None = Field(default=None, max_length=20)


class ClientStoreCreated(BaseModel):
    brand: PlatformBrandRead
    # New account: the emailed set-password link, to send on WhatsApp too. None
    # when the email already had an account (its owner signs in as usual).
    set_password_link: str | None
    existing_account: bool


async def _brand(session: AsyncSession, brand_id: UUID) -> Tenant:
    tenant = await session.get(Tenant, brand_id)
    if tenant is None:
        raise NotFoundError("Brand not found", error_code=BrandErrorCode.NOT_FOUND)
    return tenant


async def _platform_read(session: AsyncSession, tenant: Tenant) -> PlatformBrandRead:
    store = await session.scalar(select(Store).where(Store.tenant_id == tenant.id))
    members = await session.scalar(
        select(func.count()).where(
            BrandMember.tenant_id == tenant.id, BrandMember.status == MemberStatus.ACTIVE.value
        )
    )
    from app.subscriptions.models import BrandSubscription, SubscriptionPlan

    plan = (
        await session.execute(
            select(SubscriptionPlan.code, BrandSubscription.status)
            .join(SubscriptionPlan, SubscriptionPlan.id == BrandSubscription.plan_id)
            .where(BrandSubscription.tenant_id == tenant.id)
        )
    ).first()
    return PlatformBrandRead(
        plan_code=plan.code if plan else None,
        subscription_status=plan.status if plan else None,
        brand=BrandRead.model_validate(tenant),
        store=store_read(store) if store else None,
        member_count=members or 0,
        suspended_at=tenant.suspended_at,
        suspension_reason=tenant.suspension_reason,
    )


@router.get("/brands", response_model=ApiResponse[list[PlatformBrandRead]], summary="Every brand")
async def list_brands(
    params: Annotated[BrandQuery, Query()],
    admin: PlatformAdmin,
    session: AsyncSession = Depends(get_db),
) -> ApiResponse[list[PlatformBrandRead]]:
    query = select(Tenant)
    if params.search:
        like = f"%{params.search.strip()}%"
        query = query.where(or_(Tenant.name.ilike(like), Tenant.slug.ilike(like)))
    if params.status:
        query = query.where(Tenant.status == params.status.value)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    tenants = await session.scalars(
        query.order_by(Tenant.created_at.desc())
        .offset((params.page - 1) * params.page_size)
        .limit(params.page_size)
    )
    items = [await _platform_read(session, t) for t in tenants]
    return paginated(items, total_items=total or 0, params=params, message="Brands")


@router.post(
    "/brands/{brand_id}/suspend", response_model=ApiResponse[PlatformBrandRead], summary="Suspend a brand"
)
async def suspend_brand(
    brand_id: UUID,
    data: SuspendBrand,
    admin: PlatformAdmin,
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> ApiResponse[PlatformBrandRead]:
    tenant = await _brand(session, brand_id)
    tenant.status = BrandStatus.SUSPENDED.value
    tenant.is_active = False
    tenant.suspended_at = datetime.now(timezone.utc)
    tenant.suspension_reason = data.reason
    await record_platform_action(
        session, tenant.id, admin.email, "brand.suspended", "brand", tenant.id,
        summary=f"Suspended: {data.reason}", request=request,
    )
    await session.commit()
    await session.refresh(tenant)
    return ok(await _platform_read(session, tenant), message="Brand suspended")


@router.get("/templates", response_model=ApiResponse[list[TemplateRead]], summary="Every registered store template")
async def list_templates(admin: PlatformAdmin) -> ApiResponse[list[TemplateRead]]:
    return ok([TemplateRead(**vars(info), level=LEVELS[level_of(info.key)][0]) for info in REGISTRY.values()], message="Templates")


@router.post(
    "/brands/{brand_id}/template",
    response_model=ApiResponse[PlatformBrandRead],
    summary="Put any template live on a brand's store, whatever its plan",
)
async def assign_template(
    brand_id: UUID,
    data: AssignTemplate,
    admin: PlatformAdmin,
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> ApiResponse[PlatformBrandRead]:
    from app.themes.service import ThemeService

    tenant = await _brand(session, brand_id)
    store = await session.scalar(select(Store).where(Store.tenant_id == tenant.id))
    if store is None:
        raise NotFoundError("This brand has no store yet", error_code=StoreErrorCode.NOT_FOUND)
    before = store.theme
    await ThemeService(session, tenant).assign_by_operator(data.template)
    await record_platform_action(
        session, tenant.id, admin.email, "store.template_assigned", "store", store.id,
        summary=f"Template set to {REGISTRY[data.template].name}",
        changes={"template": {"from": before, "to": data.template}}, request=request,
    )
    await session.commit()
    await session.refresh(tenant)
    return ok(await _platform_read(session, tenant), message="Template assigned")


@router.post(
    "/brands/{brand_id}/activate", response_model=ApiResponse[PlatformBrandRead], summary="Reinstate a brand"
)
async def activate_brand(
    brand_id: UUID, admin: PlatformAdmin, request: Request, session: AsyncSession = Depends(get_db)
) -> ApiResponse[PlatformBrandRead]:
    tenant = await _brand(session, brand_id)
    tenant.status = BrandStatus.ACTIVE.value
    tenant.is_active = True
    tenant.suspended_at = None
    tenant.suspension_reason = None
    if tenant.closed_at is not None:
        from app.lifecycle.removal import reopen

        await reopen(session, tenant)
    await record_platform_action(
        session, tenant.id, admin.email, "brand.reinstated", "brand", tenant.id,
        summary="Reinstated", request=request,
    )
    await session.commit()
    await session.refresh(tenant)
    return ok(await _platform_read(session, tenant), message="Brand reinstated")


@router.post(
    "/domains/{domain_id}/verify",
    response_model=ApiResponse[DomainRead],
    summary="Mark a custom domain verified so it starts serving",
)
async def verify_domain(
    domain_id: UUID, admin: PlatformAdmin, request: Request, session: AsyncSession = Depends(get_db)
) -> ApiResponse[DomainRead]:
    domain = await _domain(session, domain_id)
    if domain.verified_at is None:
        domain.verified_at = datetime.now(timezone.utc)
        await record_platform_action(
            session, domain.tenant_id, admin.email, "domain.verified", "domain", domain.id,
            summary=f"Verified {domain.domain} by hand", request=request,
        )
    await session.commit()
    await session.refresh(domain)
    return ok(domain_read(domain), message="Domain verified")


async def _domain(session: AsyncSession, domain_id: UUID) -> TenantDomain:
    domain = await session.get(TenantDomain, domain_id)
    if domain is None:
        raise NotFoundError("Domain not found", error_code=StoreErrorCode.DOMAIN_NOT_FOUND)
    return domain


class PrivateTemplate(BaseModel):
    template: Template | None  # None: stop building, the live one stays


class PrivateTemplateRead(BaseModel):
    template: str | None
    preview_url: str | None  # shows the private template; shoppers keep seeing the live one


async def _private(session: AsyncSession, tenant: Tenant) -> PrivateTemplateRead:
    from app.lifecycle.router import preview_url
    from app.themes.service import private_document

    document = await private_document(session, tenant)
    subdomain = await session.scalar(select(Store.subdomain).where(Store.tenant_id == tenant.id))
    return PrivateTemplateRead(template=document["template"], preview_url=preview_url(subdomain, tenant.id)) if document else PrivateTemplateRead(template=None, preview_url=None)


@router.get("/brands/{brand_id}/private-template", response_model=ApiResponse[PrivateTemplateRead], summary="The template being built privately")
async def read_private_template(brand_id: UUID, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    return ok(await _private(session, await _brand(session, brand_id)), message="Private template")


@router.put("/brands/{brand_id}/private-template", response_model=ApiResponse[PrivateTemplateRead], summary="Build a new template privately while the live one stays")
async def build_private_template(brand_id: UUID, data: PrivateTemplate, admin: PlatformAdmin, request: Request, session: AsyncSession = Depends(get_db)):
    from app.themes.service import ThemeService

    tenant = await _brand(session, brand_id)
    await ThemeService(session, tenant).build_privately(data.template)
    await record_platform_action(
        session, tenant.id, admin.email, "store.template_private", "store", tenant.id, request=request,
        summary=f"Building {REGISTRY[data.template].name} privately" if data.template else "Private template thrown away",
    )  # fmt: skip
    await session.commit()
    return ok(await _private(session, tenant), message="Saved")


@router.post("/brands/{brand_id}/private-template/switch", response_model=ApiResponse[PrivateTemplateRead], summary="Put the privately built template live")
async def switch_template(brand_id: UUID, admin: PlatformAdmin, request: Request, session: AsyncSession = Depends(get_db)):
    from app.themes.service import ThemeService

    tenant = await _brand(session, brand_id)
    before = await session.scalar(select(Store.theme).where(Store.tenant_id == tenant.id))
    now = await ThemeService(session, tenant).switch_to_build()
    await record_platform_action(
        session, tenant.id, admin.email, "store.template_assigned", "store", tenant.id, request=request,
        summary=f"Switched to {REGISTRY[now].name}, built privately", changes={"template": {"from": before, "to": now}},
    )  # fmt: skip
    await session.commit()
    return ok(await _private(session, tenant), message="The new template is live")


class DomainExpiry(BaseModel):
    expires_on: date | None = None


@router.put("/domains/{domain_id}/expiry", response_model=ApiResponse[DomainRead], summary="Type in when a domain runs out")
async def set_domain_expiry(domain_id: UUID, data: DomainExpiry, admin: PlatformAdmin, request: Request, session: AsyncSession = Depends(get_db)):
    from app.stores.expiry import set_by_team

    domain = await _domain(session, domain_id)
    set_by_team(domain, data.expires_on)
    await record_platform_action(
        session, domain.tenant_id, admin.email, "domain.expiry_set", "domain", domain.id, request=request,
        summary=f"{domain.domain}: runs out on {data.expires_on:%d %b %Y}" if data.expires_on else f"{domain.domain}: expiry date removed",
    )  # fmt: skip
    await session.commit()
    await session.refresh(domain)
    return ok(domain_read(domain), message="Date saved")


@router.post("/domains/{domain_id}/expiry/look-up", response_model=ApiResponse[DomainRead], summary="Look the expiry date up now")
async def look_up_domain_expiry(domain_id: UUID, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    from app.core import flags
    from app.stores.expiry import refresh

    flags.require_enabled(flags.PlatformFlag.DOMAIN_REMINDERS)
    domain = await _domain(session, domain_id)
    await refresh(domain, datetime.now(timezone.utc))
    await session.commit()
    await session.refresh(domain)
    return ok(domain_read(domain), message="Looked up" if domain.expires_at else "The registry doesn't say. Type the date in.")


class PlatformDomainRead(BaseModel):
    domain: DomainRead
    brand_id: UUID
    brand_name: str
    store_subdomain: str | None


class DomainQuery(PageParams):
    status: Literal["pending", "verified"] | None = None
    search: str | None = Field(default=None, max_length=100)


@router.get(
    "/domains",
    response_model=ApiResponse[list[PlatformDomainRead]],
    summary="Custom domains across brands (pending first)",
)
async def list_domains(
    params: Annotated[DomainQuery, Query()],
    admin: PlatformAdmin,
    session: AsyncSession = Depends(get_db),
) -> ApiResponse[list[PlatformDomainRead]]:
    query = (
        select(TenantDomain, Tenant.name, Store.subdomain)
        .join(Tenant, Tenant.id == TenantDomain.tenant_id)
        .outerjoin(Store, Store.tenant_id == TenantDomain.tenant_id)
    )
    if params.status == "pending":
        query = query.where(TenantDomain.verified_at.is_(None))
    elif params.status == "verified":
        query = query.where(TenantDomain.verified_at.is_not(None))
    if params.search:
        like = f"%{params.search.strip().lower()}%"
        query = query.where(or_(TenantDomain.domain.ilike(like), Tenant.name.ilike(like)))
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (
        await session.execute(
            query.order_by(TenantDomain.verified_at.is_not(None), TenantDomain.created_at.desc())
            .offset((params.page - 1) * params.page_size)
            .limit(params.page_size)
        )
    ).all()
    items = [
        PlatformDomainRead(
            domain=domain_read(domain), brand_id=domain.tenant_id, brand_name=name, store_subdomain=subdomain
        )
        for domain, name, subdomain in rows
    ]
    return paginated(items, total_items=total or 0, params=params, message="Domains")


@router.post(
    "/domains/{domain_id}/check",
    response_model=ApiResponse[DomainCheckRead],
    summary="Look up a domain's TXT record; a match verifies it",
)
async def check_domain(
    domain_id: UUID, admin: PlatformAdmin, request: Request, session: AsyncSession = Depends(get_db)
) -> ApiResponse[DomainCheckRead]:
    domain = await _domain(session, domain_id)
    result = await check_ownership(domain.domain, domain.verification_token)
    if result.verified and domain.verified_at is None:
        domain.verified_at = datetime.now(timezone.utc)
        await record_platform_action(
            session, domain.tenant_id, admin.email, "domain.verified", "domain", domain.id,
            summary=f"Verified {domain.domain} by DNS", request=request,
        )
        await session.commit()
        await session.refresh(domain)
    store = await session.scalar(select(Store).where(Store.tenant_id == domain.tenant_id))
    return ok(domain_check_read(domain, result, store), message="Domain verified" if result.verified else "Not verified")


class PlatformOverview(BaseModel):
    brands_total: int
    brands_active: int
    brands_suspended: int
    stores_published: int
    domains_pending: int
    merchant_accounts: int


@router.get("/overview", response_model=ApiResponse[PlatformOverview], summary="Platform totals")
async def overview(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)) -> ApiResponse[PlatformOverview]:
    """Counts only. Brands' business data (orders, customers) is not exposed here."""
    by_status = dict(
        (await session.execute(select(Tenant.status, func.count()).group_by(Tenant.status))).all()
    )
    published = await session.scalar(
        select(func.count()).select_from(Store).where(Store.published.is_(True))
    )
    pending = await session.scalar(
        select(func.count()).select_from(TenantDomain).where(TenantDomain.verified_at.is_(None))
    )
    accounts = await session.scalar(select(func.count()).select_from(MerchantAccount))
    return ok(
        PlatformOverview(
            brands_total=sum(by_status.values()),
            brands_active=by_status.get(BrandStatus.ACTIVE.value, 0),
            brands_suspended=by_status.get(BrandStatus.SUSPENDED.value, 0),
            stores_published=published or 0,
            domains_pending=pending or 0,
            merchant_accounts=accounts or 0,
        ),
        message="Platform overview",
    )


@router.post(
    "/clients",
    response_model=ApiResponse[ClientStoreCreated],
    status_code=201,
    summary="Set up a store for a client: their account (no password) and brand, with a set-password email",
)
async def create_client_store(
    data: ClientStoreCreate, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)
) -> ApiResponse[ClientStoreCreated]:
    import secrets

    from app.auth.security import hash_password
    from app.brands.service import BrandService
    from app.notifications import password_reset
    from app.subscriptions.audit import record_platform_event

    from app.stores.service import check_subdomain_available

    # Refuse a taken address before anything is made, so a failure leaves no account behind.
    await check_subdomain_available(session, data.subdomain)
    account = await session.scalar(select(MerchantAccount).where(MerchantAccount.email == data.owner_email))
    existing = account is not None
    if account is None:
        # A random password nobody is told: the owner sets their own from the emailed link.
        account = MerchantAccount(
            email=data.owner_email,
            name=data.owner_name.strip(),
            phone=data.owner_phone,
            password_hash=await hash_password(secrets.token_urlsafe(32)),
        )
        session.add(account)
        await session.flush()
    elif data.owner_phone and not account.phone:
        account.phone = data.owner_phone  # the phone given here shows on the owner's profile
    registered = await BrandService(session, account).register(
        BrandRegister(
            name=data.store_name,
            subdomain=data.subdomain,
            description=data.description,
            contact_email=data.owner_email,
            phone=data.support_phone or data.owner_phone,
        ),
        # A store built in advance for this client (listed in AUTO_LIVE_SUBDOMAINS) is live at once.
        publish=data.subdomain.lower() in get_settings().auto_live_subdomain_set,
    )  # commits the account and brand together
    tenant = await _brand(session, registered.brand.id)
    if registered.store.published:  # opened by the team: shoppers see it before anything is paid
        from app.lifecycle.service import went_live

        await went_live(session, tenant.id)
    link = None if existing else await password_reset.invite(session, account, tenant.name)
    summary = f"Store {tenant.name} set up for {data.owner_email} by the platform team"
    await record_platform_action(session, tenant.id, admin.email, "brand.created_for_client", "brand", tenant.id, summary=summary, request=request)
    await record_platform_event(
        session, admin.email, "brand.created_for_client", "brand", str(tenant.id), summary,
        {"owner_email": data.owner_email, "subdomain": data.subdomain, "new_account": not existing},
        tenant_id=tenant.id, request=request,
    )  # fmt: skip
    await session.commit()
    return ok(
        ClientStoreCreated(brand=await _platform_read(session, tenant), set_password_link=link, existing_account=existing),
        message="Store created",
    )
