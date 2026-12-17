"""Pro tools that bring customers: ads tracking, the abandoned cart list and
the Instagram / Google product feed. Each is gated by its plan feature; a
Basic store gets 402 FEATURE_NOT_IN_PLAN and its storefront loads none of it.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import quote
from uuid import UUID
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.brands.dependencies import BrandManager
from app.cart.models import Cart, CartItem, CartStatus
from app.cart.router import CartOwner, cart_owner
from app.cart.service import CartService
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.responses import ApiResponse, ok
from app.subscriptions.constants import Feature
from app.subscriptions.entitlements import feature_required, has_feature
from app.tenants.resolver import CurrentTenant

router = APIRouter(tags=["Pro tools"])
storefront_router = APIRouter(prefix="/storefront", tags=["Storefront"])

PIXEL = re.compile(r"^\d{6,20}$")
GA = re.compile(r"^G-[A-Z0-9]{4,16}$")
# A cart counts as abandoned once untouched this long.
ABANDONED_AFTER = timedelta(hours=1)
ABANDONED_WINDOW = timedelta(days=30)


# ------------------------------------------------------------- ads tracking


class AdsTracking(BaseModel):
    meta_pixel_id: str | None = Field(default=None, max_length=20)
    ga_measurement_id: str | None = Field(default=None, max_length=20)

    @field_validator("meta_pixel_id")
    @classmethod
    def _pixel(cls, value: str | None) -> str | None:
        value = (value or "").strip() or None
        if value is not None and not PIXEL.match(value):
            raise ValueError("A Meta Pixel ID is a number, like 123456789012345")
        return value

    @field_validator("ga_measurement_id")
    @classmethod
    def _ga(cls, value: str | None) -> str | None:
        value = (value or "").strip().upper() or None
        if value is not None and not GA.match(value):
            raise ValueError("A Google Analytics ID looks like G-XXXXXXXXXX")
        return value


ADS = [feature_required(Feature.ADS_TRACKING)]


@router.get("/brand/ads-tracking", response_model=ApiResponse[AdsTracking], dependencies=ADS, summary="Meta Pixel and Google Analytics IDs")
async def get_ads(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    from app.stores.service import StoreService

    store = await StoreService(session, tenant).get()
    return ok(AdsTracking(meta_pixel_id=store.meta_pixel_id, ga_measurement_id=store.ga_measurement_id), message="Ads tracking")


@router.put("/brand/ads-tracking", response_model=ApiResponse[AdsTracking], dependencies=ADS, summary="Save Meta Pixel and Google Analytics IDs")
async def put_ads(data: AdsTracking, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    from app.audit.service import record_activity
    from app.stores.service import StoreService

    store = await StoreService(session, tenant).get()
    store.meta_pixel_id, store.ga_measurement_id = data.meta_pixel_id, data.ga_measurement_id
    await record_activity(session, user, "store.ads_tracking", "store", store.id, summary="Ads tracking IDs changed")
    await session.commit()
    return ok(data, message="Saved: your storefront now reports to these accounts")


# --------------------------------------------------------- abandoned carts


class CartContact(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=255)


class AbandonedItem(BaseModel):
    name: str
    quantity: int


class AbandonedCart(BaseModel):
    id: UUID
    name: str | None
    phone: str | None
    email: str | None
    items: list[AbandonedItem]
    item_count: int
    value: Decimal
    last_activity_at: datetime
    whatsapp_url: str | None


def _digits(phone: str | None) -> str | None:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 10:
        digits = "91" + digits
    return digits if 11 <= len(digits) <= 15 else None


def whatsapp_link(phone: str | None, name: str | None, store_name: str, items: list[str], cart_url: str) -> str | None:
    """A wa.me link with a ready message. The seller taps it and sends it by hand."""
    digits = _digits(phone)
    if digits is None:
        return None
    hello = f"Hi {name.split()[0]}" if name and name.strip() else "Hi"
    things = ", ".join(items[:3]) + (" and more" if len(items) > 3 else "")
    text = f"{hello}, this is {store_name}. You left {things} in your cart. Shall I help you finish your order? {cart_url}"
    return f"https://wa.me/{digits}?text={quote(text)}"


@storefront_router.put("/cart/contact", response_model=ApiResponse[dict], summary="Save the shopper's contact on their cart (Pro stores)")
async def save_cart_contact(
    data: CartContact, tenant: CurrentTenant, session: AsyncSession = Depends(get_db), owner: CartOwner = Depends(cart_owner)
):
    """Checkout calls this as the shopper types. A no-op unless the store's plan has the abandoned cart list."""
    if not await has_feature(session, tenant.id, Feature.ABANDONED_CART_LIST):
        return ok({"saved": False}, message="Not used by this store")
    cart = await CartService(session, owner.tenant_id, owner.customer_id, guest_token=owner.guest_token).active_cart()
    if cart is None:
        return ok({"saved": False}, message="No cart")
    cart.contact_name = (data.name or "").strip() or cart.contact_name
    cart.contact_phone = (data.phone or "").strip() or cart.contact_phone
    cart.contact_email = (data.email or "").strip().lower() or cart.contact_email
    cart.contact_at = datetime.now(timezone.utc)
    await session.commit()
    return ok({"saved": True}, message="Saved")


@router.get(
    "/admin/abandoned-carts", response_model=ApiResponse[list[AbandonedCart]],
    dependencies=[feature_required(Feature.ABANDONED_CART_LIST)], summary="Carts left with items and a contact",
)  # fmt: skip
async def abandoned_carts(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    from app.catalogue.models import Product, ProductVariant
    from app.stores.service import StoreService, store_url
    from app.users.models import User

    now = datetime.now(timezone.utc)
    store = await StoreService(session, tenant).get()
    carts = (
        await session.execute(
            select(Cart, User)
            .outerjoin(User, User.id == Cart.customer_id)
            .where(
                Cart.tenant_id == tenant.id,
                Cart.status == CartStatus.ACTIVE.value,
                Cart.last_activity_at < now - ABANDONED_AFTER,
                Cart.last_activity_at > now - ABANDONED_WINDOW,
            )
            .order_by(Cart.last_activity_at.desc())
            .limit(200)
        )
    ).all()
    result = []
    for cart, customer in carts:
        name = cart.contact_name or (customer.name if customer else None)
        phone = cart.contact_phone or (customer.phone if customer else None)
        email = cart.contact_email or (customer.email if customer else None)
        if not (phone or email):
            continue
        rows = (
            await session.execute(
                select(Product.name, CartItem.quantity, func.coalesce(ProductVariant.sale_price, ProductVariant.price))
                .join(ProductVariant, ProductVariant.id == CartItem.variant_id)
                .join(Product, Product.id == ProductVariant.product_id)
                .where(CartItem.cart_id == cart.id, CartItem.tenant_id == tenant.id)
            )
        ).all()
        if not rows:
            continue
        items = [AbandonedItem(name=n, quantity=q) for n, q, _ in rows]
        result.append(AbandonedCart(
            id=cart.id, name=name, phone=phone, email=email, items=items,
            item_count=sum(i.quantity for i in items), value=sum((Decimal(p) * q for _, q, p in rows), Decimal(0)),
            last_activity_at=cart.last_activity_at,
            whatsapp_url=whatsapp_link(phone, name, store.name, [i.name for i in items], f"{store_url(store).rstrip('/')}/cart"),
        ))  # fmt: skip
    return ok(result, message="Abandoned carts")


# -------------------------------------------------------------- product feed


class FeedInfo(BaseModel):
    ready: bool
    feed_url: str | None
    domain: str | None
    reason: str | None


async def _verified_domain(session: AsyncSession, tenant_id: UUID) -> str | None:
    from app.tenants.models import TenantDomain

    return await session.scalar(
        select(TenantDomain.domain)
        .where(TenantDomain.tenant_id == tenant_id, TenantDomain.verified_at.is_not(None))
        .order_by(TenantDomain.is_primary.desc(), TenantDomain.verified_at)
        .limit(1)
    )


@router.get(
    "/brand/product-feed", response_model=ApiResponse[FeedInfo],
    dependencies=[feature_required(Feature.PRODUCT_FEED)], summary="The product feed URL for Meta and Google",
)  # fmt: skip
async def feed_info(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    domain = await _verified_domain(session, tenant.id)
    if domain is None:
        return ok(FeedInfo(ready=False, feed_url=None, domain=None, reason="Your own domain must be set up and verified first."), message="Product feed")
    return ok(FeedInfo(ready=True, feed_url=f"https://{domain}/api/v1/storefront/product-feed.xml", domain=domain, reason=None), message="Product feed")


@storefront_router.get("/product-feed.xml", summary="Product feed (RSS 2.0 with g: fields) for Meta Commerce Manager and Google Merchant Center")
async def product_feed(tenant: CurrentTenant, session: AsyncSession = Depends(get_db)) -> Response:
    from app.catalogue.constants import CatalogueStatus
    from app.catalogue.models import InventoryItem, Product, ProductImage, ProductVariant

    domain = await _verified_domain(session, tenant.id)
    if domain is None or not await has_feature(session, tenant.id, Feature.PRODUCT_FEED):
        raise NotFoundError("No product feed for this store")
    base = f"https://{domain}"
    products = (
        await session.scalars(
            select(Product)
            .where(Product.tenant_id == tenant.id, Product.status == CatalogueStatus.ACTIVE.value)
            .order_by(Product.created_at)
            .limit(5000)
        )
    ).all()
    items = []
    for product in products:
        images = (
            await session.scalars(
                select(ProductImage.url).where(ProductImage.product_id == product.id, ProductImage.tenant_id == tenant.id)
                .order_by(ProductImage.is_primary.desc(), ProductImage.sort_order)
            )
        ).all()  # fmt: skip
        variants = (
            await session.execute(
                select(ProductVariant, InventoryItem.available_quantity)
                .outerjoin(InventoryItem, InventoryItem.variant_id == ProductVariant.id)
                .where(ProductVariant.product_id == product.id, ProductVariant.tenant_id == tenant.id,
                       ProductVariant.status == CatalogueStatus.ACTIVE.value)
            )
        ).all()  # fmt: skip
        if not images or not variants:
            continue  # both catalogues reject an item without a picture or a price
        for variant, stock in variants:
            fields = {
                "g:id": variant.sku,
                "g:item_group_id": str(product.id),
                "g:title": product.name if len(variants) == 1 else f"{product.name} - {variant.name}",
                "g:description": (product.short_description or product.description or product.name)[:5000],
                "g:link": f"{base}/products/{product.slug}",
                "g:image_link": images[0],
                "g:availability": "in stock" if (stock or 0) > 0 else "out of stock",
                "g:price": f"{variant.price:.2f} INR",
                "g:condition": "new",
                "g:brand": product.brand or tenant.name,
            }
            if variant.sale_price is not None and variant.sale_price < variant.price:
                fields["g:sale_price"] = f"{variant.sale_price:.2f} INR"
            extra = "".join(f"<g:additional_image_link>{escape(url)}</g:additional_image_link>" for url in images[1:10])
            items.append("<item>" + "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in fields.items()) + extra + "</item>")
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0"><channel>'
        f"<title>{escape(tenant.name)}</title><link>{escape(base)}</link><description>{escape(tenant.name)} products</description>"
        + "".join(items)
        + "</channel></rss>"
    )
    return Response(xml, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600"})

