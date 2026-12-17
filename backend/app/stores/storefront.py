"""Public: which brand and store a storefront host belongs to.

The frontend calls this first on every host to learn the brand's name, logo,
colours and theme. The brand comes from the hostname (or, for a brand's own
staff previewing an unpublished store, their token), never from a parameter.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cod.models import CodSettings
from app.core.config import get_settings
from app.core.database import get_db
from app.core.responses import ApiResponse, ok
from app.payments import gateway
from app.stores.service import StoreService, store_url
from app.subscriptions.constants import Feature
from app.subscriptions.entitlements import has_feature
from app.tenants.models import Tenant
from app.tenants.resolver import LOOPBACK_HOSTS, CurrentTenant, request_hostname
from app.themes.service import published_document

router = APIRouter(prefix="/storefront", tags=["Storefront-Store"])


class StorefrontBrandRead(BaseModel):
    name: str
    slug: str
    description: str | None
    logo_url: str | None
    currency: str


class StorefrontStoreRead(BaseModel):
    name: str
    subdomain: str
    url: str
    theme: str
    logo_url: str | None
    favicon_url: str | None
    primary_color: str | None
    secondary_color: str | None


class StorefrontPaymentsRead(BaseModel):
    online: bool  # the brand has a working Razorpay account connected
    razorpay_key_id: str | None  # public by design: Razorpay Checkout needs it
    cod: bool = False  # the store takes cash on delivery (limits per order still apply at checkout)


class PlatformHomeRead(BaseModel):
    """Where the Ecommee website's buttons go."""

    signup_url: str  # "Start your store": sign-up, details, payment, review
    console_url: str  # the console's sign-in
    demo_url: str  # the demo store


class StorefrontResolveRead(BaseModel):
    brand: StorefrontBrandRead
    store: StorefrontStoreRead
    payments: StorefrontPaymentsRead
    preview: bool  # True when the store is unpublished and a staff member is viewing it
    # The published theme document (app.themes.schemas.ThemeDocument); the storefront draws it.
    theme: dict[str, Any]
    # Set only on the platform's own root domain (ecommee.online; localhost in
    # development): the storefront shows the Ecommee website there, not a shop.
    platform_home: PlatformHomeRead | None = None
    # Shoppers may sign in, see their account and keep a wishlist (not on Basic).
    # False on Basic: guest orders only.
    customer_accounts: bool = True


def platform_home(request: Request, tenant: Tenant) -> PlatformHomeRead | None:
    settings = get_settings()
    if tenant.slug != settings.seed_tenant_slug:
        return None
    host = request_hostname(request)
    root = settings.platform_root_domain.strip().lower().strip(".")
    local = host in LOOPBACK_HOSTS and not settings.is_production
    if not (local or host in {root, f"www.{root}"}):
        return None
    console = settings.console_base_url
    demo = "http://demo.localhost:3000" if local or root == "localhost" else f"https://demo.{root}"
    return PlatformHomeRead(signup_url=f"{console}/start", console_url=f"{console}/", demo_url=demo)


@router.get(
    "/resolve",
    response_model=ApiResponse[StorefrontResolveRead],
    summary="The brand and store this storefront host serves",
)
async def resolve_storefront(
    tenant: CurrentTenant, request: Request, response: Response, session: AsyncSession = Depends(get_db)
) -> ApiResponse[StorefrontResolveRead]:
    store = await StoreService(session, tenant).get()
    # Never cached: a suspended or unpublished store must stop serving at once,
    # and theme changes show on the next page view.
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Host, Authorization"
    key_id = await gateway.public_key_id(session, tenant.id)
    cod = await session.scalar(select(CodSettings.is_enabled).where(CodSettings.tenant_id == tenant.id))
    theme = await published_document(session, tenant, store)
    return ok(
        StorefrontResolveRead(
            brand=StorefrontBrandRead(
                name=tenant.name,
                slug=tenant.slug,
                description=tenant.description,
                logo_url=tenant.logo_url,
                currency=tenant.currency,
            ),
            store=StorefrontStoreRead(
                name=store.name,
                subdomain=store.subdomain,
                url=store_url(store),
                theme=store.theme,
                logo_url=store.logo_url or tenant.logo_url,
                favicon_url=store.favicon_url,
                primary_color=store.primary_color,
                secondary_color=store.secondary_color,
            ),
            payments=StorefrontPaymentsRead(online=key_id is not None, razorpay_key_id=key_id, cod=bool(cod)),
            preview=not store.published,
            theme=theme,
            platform_home=platform_home(request, tenant),
            customer_accounts=await has_feature(session, tenant.id, Feature.CUSTOMER_ACCOUNTS),
        ),
        message="Storefront",
    )
