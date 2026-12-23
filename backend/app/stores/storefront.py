"""Public: which brand and store a storefront host belongs to.

The frontend calls this first on every host to learn the brand's name, logo,
colours and theme. The brand comes from the hostname (or, for a brand's own
staff previewing an unpublished store, their token), never from a parameter.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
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
from app.tenants.resolver import LOOPBACK_HOSTS, CurrentTenant, has_private_link, request_hostname
from app.themes.service import private_document, published_document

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

    # "Start your store": sign-up, details, payment, review. None while public sign-up is closed.
    signup_url: str | None
    console_url: str  # the console's sign-in
    demo_url: str  # the demo store


class StorefrontFeaturesRead(BaseModel):
    whatsapp_order_button: bool = False  # "Order on WhatsApp" on product pages
    whatsapp_number: str | None = None  # where that button sends the message
    powered_by_footer: bool = False  # small "Powered by Ecommee" in the footer
    coupons: bool = False  # coupon field at checkout
    abandoned_cart_list: bool = False  # the checkout saves the contact the shopper types (Pro)
    whatsapp_order_requests: bool = False  # "Send order on WhatsApp" saves a WA- request the store confirms
    # Any ordering on WhatsApp at all (platform flag): off hides the no-payment WhatsApp fallbacks too.
    whatsapp_ordering: bool = False
    marketing_emails: bool = False  # the store sends offer emails (Custom extra): checkout may ask to opt in
    whatsapp_offers: bool = False  # WhatsApp messages are on for this store: checkout may ask to opt in to offers
    photo_limit: int | None = None  # photos per product shown (None = all)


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
    # What else the plan switches on for shoppers (all False unless the plan,
    # or the store's own overrides, has it: the protected stores keep theirs off).
    features: StorefrontFeaturesRead = Field(default_factory=StorefrontFeaturesRead)



def platform_home(request: Request, tenant: Tenant) -> PlatformHomeRead | None:
    from app.core import flags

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
    signup = f"{console}/start" if flags.enabled(flags.PlatformFlag.PUBLIC_SIGNUP) else None
    return PlatformHomeRead(signup_url=signup, console_url=f"{console}/", demo_url=demo)


async def storefront_features(session: AsyncSession, tenant_id, store) -> StorefrontFeaturesRead:
    from app.cms.models import SiteSettings
    from app.core import flags
    from app.subscriptions.constants import Limit
    from app.subscriptions.entitlements import get_entitlements

    ordering = flags.enabled(flags.PlatformFlag.WHATSAPP_ORDERS)
    ent = await get_entitlements(session, tenant_id)
    if ent.unrestricted:
        # Stores without a plan row (internal/legacy): nothing new switched on.
        return StorefrontFeaturesRead(whatsapp_ordering=ordering)
    from app.whatsapp.service import allowed as whatsapp_allowed

    whatsapp = None
    if ent.has(Feature.WHATSAPP_ORDER_BUTTON):
        whatsapp = await session.scalar(select(SiteSettings.whatsapp_number).where(SiteSettings.tenant_id == tenant_id))
    return StorefrontFeaturesRead(
        whatsapp_order_button=bool(whatsapp),
        whatsapp_number=whatsapp or None,
        powered_by_footer=ent.has(Feature.POWERED_BY_FOOTER),
        coupons=ent.has(Feature.COUPONS),
        abandoned_cart_list=ent.has(Feature.ABANDONED_CART_LIST),
        whatsapp_order_requests=ent.has(Feature.WHATSAPP_ORDER_REQUESTS),
        whatsapp_ordering=ordering,
        marketing_emails=ent.has(Feature.EMAIL_CAMPAIGNS),
        whatsapp_offers=await whatsapp_allowed(session, tenant_id),
        photo_limit=ent.limit(Limit.PHOTOS),
    )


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
    building = await private_document(session, tenant) if has_private_link(request, tenant) else None
    theme = building or theme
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
                theme=building["template"] if building else store.theme,
                logo_url=store.logo_url or tenant.logo_url,
                favicon_url=store.favicon_url,
                primary_color=store.primary_color,
                secondary_color=store.secondary_color,
            ),
            payments=StorefrontPaymentsRead(online=key_id is not None, razorpay_key_id=key_id, cod=bool(cod)),
            preview=not store.published or building is not None,
            theme=theme,
            platform_home=platform_home(request, tenant),
            customer_accounts=await has_feature(session, tenant.id, Feature.CUSTOMER_ACCOUNTS),
            features=await storefront_features(session, tenant.id, store),
        ),
        message="Storefront",
    )
