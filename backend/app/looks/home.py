"""What a storefront's home page shows.

- ``looks``: the brand's own published lookbooks (those with at least one
  pinned product that can be bought right now).
- ``demo_looks``: the built-in sample looks. Only the platform's own demo
  store (on the internal PLATFORM plan) gets them; they pin that store's
  sample products and would be empty or wrong anywhere else.
- ``products``: every other brand with no lookbook to show: a clean product
  grid of its featured products, or its newest ones when none is featured.
"""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalogue.constants import CatalogueStatus, ProductSort
from app.catalogue.models import InventoryItem, Product, ProductVariant
from app.catalogue.schemas import ProductSummaryStorefrontRead, StorefrontProductQuery
from app.catalogue.serializers import storefront_summary
from app.catalogue.service import ProductService
from app.core.database import get_db
from app.core.responses import ApiResponse, ok
from app.looks.models import Look, LookItem
from app.subscriptions.constants import Feature
from app.subscriptions.entitlements import has_feature
from app.subscriptions.models import BrandSubscription, SubscriptionPlan
from app.tenants.resolver import CurrentTenant

router = APIRouter(prefix="/storefront", tags=["Storefront-Looks"])

HOME_PRODUCTS = 12
DEMO_PLAN = "PLATFORM"
_WORDS = ("No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve")


def looks_subtitle(count: int) -> str:
    """'Six looks, styled head to toe…' for the number of looks actually shown."""
    number = _WORDS[count] if 0 <= count < len(_WORDS) else str(count)
    noun = "look" if count == 1 else "looks"
    return f"{number} {noun}, styled head to toe. Tap a pin to see the piece."


async def sellable_product_ids(session: AsyncSession, tenant_id: uuid.UUID, product_ids: set[uuid.UUID]) -> set[uuid.UUID]:
    """The given products that are live and have at least one variant in stock."""
    if not product_ids:
        return set()
    rows = await session.scalars(
        select(Product.id)
        .join(ProductVariant, (ProductVariant.product_id == Product.id) & (ProductVariant.tenant_id == Product.tenant_id))
        .join(InventoryItem, (InventoryItem.variant_id == ProductVariant.id) & (InventoryItem.tenant_id == ProductVariant.tenant_id))
        .where(
            Product.tenant_id == tenant_id,
            Product.id.in_(product_ids),
            Product.status == CatalogueStatus.ACTIVE.value,
            ProductVariant.status == CatalogueStatus.ACTIVE.value,
            InventoryItem.available_quantity - InventoryItem.reserved_quantity > 0,
        )
        .distinct()
    )
    return set(rows.all())


async def shoppable_looks(session: AsyncSession, tenant_id: uuid.UUID) -> list[Look]:
    """Published looks with at least one pinned product a shopper can buy now.

    A look whose every pin is sold out (or no longer live) is skipped. A brand
    whose plan has no lookbooks (Basic) shows none, published or not.
    """
    if not await has_feature(session, tenant_id, Feature.LOOKBOOKS):
        return []
    looks = (
        await session.scalars(
            select(Look)
            .where(Look.tenant_id == tenant_id, Look.status == "PUBLISHED")
            .order_by(Look.sort_order, Look.published_at.desc())
        )
    ).all()
    if not looks:
        return []
    pins = (
        await session.execute(
            select(LookItem.look_id, LookItem.product_id).where(
                LookItem.tenant_id == tenant_id, LookItem.look_id.in_([look.id for look in looks])
            )
        )
    ).all()
    sellable = await sellable_product_ids(session, tenant_id, {product_id for _, product_id in pins})
    showable = {look_id for look_id, product_id in pins if product_id in sellable}
    return [look for look in looks if look.id in showable]


async def is_demo_store(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    code = await session.scalar(
        select(SubscriptionPlan.code)
        .join(BrandSubscription, BrandSubscription.plan_id == SubscriptionPlan.id)
        .where(BrandSubscription.tenant_id == tenant_id)
    )
    return code == DEMO_PLAN


class HomeRead(BaseModel):
    layout: Literal["looks", "demo_looks", "products"]
    # Published lookbooks a shopper can shop now (the runway shows exactly these).
    look_count: int
    subtitle: str | None
    products: list[ProductSummaryStorefrontRead]


@router.get("/home", response_model=ApiResponse[HomeRead], summary="What this store's home page shows")
async def storefront_home(tenant: CurrentTenant, session: AsyncSession = Depends(get_db)) -> ApiResponse[HomeRead]:
    looks = await shoppable_looks(session, tenant.id)
    if looks:
        return ok(HomeRead(layout="looks", look_count=len(looks), subtitle=looks_subtitle(len(looks)), products=[]), message="Home")
    if await is_demo_store(session, tenant.id):
        return ok(HomeRead(layout="demo_looks", look_count=0, subtitle=None, products=[]), message="Home")

    service = ProductService(session, tenant.id)
    query = StorefrontProductQuery(featured=True, sort=ProductSort.NEWEST, page=1, page_size=HOME_PRODUCTS)
    products, _ = await service.list(query, active_only=True)
    if not products:
        query = StorefrontProductQuery(sort=ProductSort.NEWEST, page=1, page_size=HOME_PRODUCTS)
        products, _ = await service.list(query, active_only=True)
    return ok(
        HomeRead(layout="products", look_count=0, subtitle=None, products=[storefront_summary(p) for p in products]),
        message="Home",
    )


async def published_look_count(session: AsyncSession, tenant_id: uuid.UUID) -> int:
    return int(
        await session.scalar(
            select(func.count()).select_from(Look).where(Look.tenant_id == tenant_id, Look.status == "PUBLISHED")
        )
        or 0
    )
