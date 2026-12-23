"""The current brand's storefront: settings, publication and custom domains.

The brand is the one the request resolved to (a brand token's membership),
never an id in the path or body.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_activity
from app.brands.dependencies import BrandManager
from app.core.database import get_db
from app.core.responses import ApiResponse, ok
from app.stores.schemas import (
    DomainCheckRead,
    DomainCreate,
    DomainRead,
    StorePublish,
    StoreRead,
    StoreUpdate,
)
from app.stores.service import StoreService, domain_check_read, domain_read, publish_blocked, store_read
from app.tenants.resolver import CurrentTenant

router = APIRouter(prefix="/brand", tags=["Brand Store"])


@router.get("/setup", response_model=ApiResponse[dict], summary="Setup checklist: what the store still needs to take orders")
async def get_setup(
    tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)
) -> ApiResponse[dict]:
    from app.stores.setup import summary, checklist

    return ok(summary(await checklist(session, tenant)), message="Setup checklist")


@router.get("/store", response_model=ApiResponse[StoreRead], summary="This brand's store")
async def get_store(
    tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)
) -> ApiResponse[StoreRead]:
    store = await StoreService(session, tenant).get()
    return ok(store_read(store, blocked=await publish_blocked(session, store)), message="Store")


@router.put("/store", response_model=ApiResponse[StoreRead], summary="Change the store's settings")
async def update_store(
    data: StoreUpdate,
    tenant: CurrentTenant,
    user: BrandManager,
    session: AsyncSession = Depends(get_db),
) -> ApiResponse[StoreRead]:
    store = await StoreService(session, tenant).update(data, user.id)
    return ok(store_read(store, blocked=await publish_blocked(session, store)), message="Store updated")


@router.post(
    "/store/publish", response_model=ApiResponse[StoreRead], summary="Publish or unpublish the store"
)
async def publish_store(
    data: StorePublish,
    tenant: CurrentTenant,
    user: BrandManager,
    session: AsyncSession = Depends(get_db),
) -> ApiResponse[StoreRead]:
    store = await StoreService(session, tenant).set_published(data.published)
    blocked = await publish_blocked(session, store)
    return ok(store_read(store, blocked=blocked), message="Store published" if data.published else "Store unpublished")


@router.get("/domains", response_model=ApiResponse[list[DomainRead]], summary="Custom domains")
async def list_domains(
    tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)
) -> ApiResponse[list[DomainRead]]:
    service = StoreService(session, tenant)
    store = await service.get()
    return ok([domain_read(d, store) for d in await service.list_domains()], message="Domains")


@router.get("/domain-notices", response_model=ApiResponse[list[dict]], summary="Own domains running out within 30 days, or run out")
async def domain_notices(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    from app.stores.expiry import notices

    return ok(await notices(session, tenant.id), message="Domain notices")


@router.post(
    "/domains",
    response_model=ApiResponse[DomainRead],
    status_code=status.HTTP_201_CREATED,
    summary="Add a custom domain (served once verified)",
)
async def add_domain(
    data: DomainCreate,
    tenant: CurrentTenant,
    user: BrandManager,
    session: AsyncSession = Depends(get_db),
) -> ApiResponse[DomainRead]:
    service = StoreService(session, tenant)
    domain = await service.add_domain(data)
    return ok(domain_read(domain, await service.get()), message="Domain added")


@router.post(
    "/domains/{domain_id}/check",
    response_model=ApiResponse[DomainCheckRead],
    summary="Check ownership (TXT), routing (CNAME/A) and HTTPS for a domain",
)
async def check_domain(
    domain_id: UUID,
    tenant: CurrentTenant,
    user: BrandManager,
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> ApiResponse[DomainCheckRead]:
    service = StoreService(session, tenant)
    domain, result, newly_verified, routing, certificate = await service.check_domain(domain_id)
    if newly_verified:
        await record_activity(
            session, user, "domain.verified", "domain", domain.id,
            summary=f"Verified {domain.domain} by DNS", request=request,
        )
    store = await service.get()
    return ok(
        domain_check_read(domain, result, store, routing, certificate),
        message="Domain verified" if result.verified else "Not verified yet",
    )


@router.delete("/domains/{domain_id}", response_model=ApiResponse[None], summary="Remove a domain")
async def remove_domain(
    domain_id: UUID,
    tenant: CurrentTenant,
    user: BrandManager,
    session: AsyncSession = Depends(get_db),
) -> ApiResponse[None]:
    await StoreService(session, tenant).remove_domain(domain_id)
    return ok(None, message="Domain removed")
