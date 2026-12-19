"""Seed the platform demo store's sample catalogue used by the runway homepage.

Eight placeholder products drawn locally (app.commands.demo_images): plain
garment shapes marked SAMPLE, never photos of real or third-party products.
They are stored in this store's own media storage like any staff upload.
The built-in runway looks (storefront `_runway/config.ts`) pin these slugs;
only the platform's own demo store (PLATFORM plan) shows those looks.

Idempotent: a product whose slug already exists is left untouched. Never
runs in production.

    docker exec tws_ec2_api python -m app.commands.seed_demo_store

`--refresh-images` also replaces the pictures of sample products that already
exist (e.g. ones seeded before the placeholders, which showed third-party
products). It deletes those products' current image rows: back up first.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import delete, select

from app.catalogue.constants import CatalogueStatus
from app.catalogue.models import Category, Product, ProductImage
from app.catalogue.schemas import (
    CategoryCreate,
    ProductCreate,
    ProductImageCreate,
    VariantCreate,
    VariantOptionValue,
)
from app.catalogue.service import CategoryService, ProductService, VariantService
from app.catalogue.uploads import store_image
from app.commands import demo_images
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, dispose_engine
from app.tenants.models import Tenant

DEMO_DESCRIPTION = (
    "Complete looks, styled head to toe. A sample store showing what an Ecommee "
    "storefront can do: lookbooks, sizes, cash on delivery and online payment."
)
BRAND = "Ecommee Sample"
APPAREL_SIZES = ["S", "M", "L", "XL"]
SHOE_SIZES = ["40", "41", "42", "43", "44", "45", "46"]
STOCK_PER_SIZE = 25


@dataclass(frozen=True)
class DemoProduct:
    slug: str
    name: str
    category: str
    blurb: str
    price: str
    picture: tuple[str, str]  # demo_images shape and colour
    sizes: list[str]
    sku: str
    featured: bool = False


PRODUCTS: list[DemoProduct] = [
    DemoProduct("dune-low-sneaker", "Dune Low Sneaker", "Footwear",
                "Low-top sneaker in sand and cream with tonal panels.", "6999.00",
                ("shoe", "#c8b89a"), SHOE_SIZES, "DUNE-LOW", True),
    DemoProduct("court-classic-sneaker", "Court Classic Sneaker", "Footwear",
                "White court sneaker with a clean cupsole and contrast collar.", "7499.00",
                ("shoe", "#d9d4cc"), SHOE_SIZES, "COURT-CLASSIC", True),
    DemoProduct("noir-leather-sneaker", "Noir Leather Sneaker", "Footwear",
                "All-black leather low-top on a clean white sole.", "6499.00",
                ("shoe", "#1f2933"), SHOE_SIZES, "NOIR-LEATHER"),
    DemoProduct("reign-graphic-tee", "Reign Graphic Tee", "Tops",
                "Heavyweight black jersey tee with a rib collar.", "1499.00",
                ("tee", "#1f2933"), APPAREL_SIZES, "REIGN-TEE", True),
    DemoProduct("sand-crew-sweatshirt", "Sand Crew Sweatshirt", "Tops",
                "Brushed-back crew sweatshirt in warm sand.", "2499.00",
                ("sweatshirt", "#c2a878"), APPAREL_SIZES, "SAND-CREW"),
    DemoProduct("varsity-hoodie", "Varsity Hoodie", "Outerwear",
                "Bottle-green hoodie in brushed fleece.", "2999.00",
                ("hoodie", "#2f5d50"), APPAREL_SIZES, "VARSITY-HOOD"),
    DemoProduct("statement-hoodie", "Statement Hoodie", "Outerwear",
                "Heather-grey hoodie with a kangaroo pocket.", "2799.00",
                ("hoodie", "#8b8f94"), APPAREL_SIZES, "STATEMENT-HOOD"),
    DemoProduct("star-graphic-hoodie", "Star Graphic Hoodie", "Outerwear",
                "Black hoodie in heavyweight loopback cotton.", "2799.00",
                ("hoodie", "#26282b"), APPAREL_SIZES, "STAR-HOOD", True),
]

CATEGORY_DESCRIPTIONS = {
    "Footwear": "Sneakers and everyday shoes.",
    "Tops": "Tees and sweatshirts.",
    "Outerwear": "Hoodies and layers.",
}


async def seed_demo_store(*, refresh_images: bool = False) -> None:
    if get_settings().is_production:
        raise RuntimeError("The demo catalogue is never seeded in production")

    async with AsyncSessionLocal() as session:
        slug = get_settings().seed_tenant_slug
        tenant = await session.scalar(select(Tenant).where(Tenant.slug == slug))
        if tenant is None:
            raise RuntimeError(f"No brand with slug {slug!r}; run app.commands.bootstrap first")

        # What the storefront reads from /storefront/resolve. No logo: the store
        # name is shown as text until the operator uploads one.
        if not tenant.description:
            tenant.description = DEMO_DESCRIPTION
        await session.commit()

        categories = {
            c.name: c
            for c in (
                await session.scalars(
                    select(Category).where(
                        Category.tenant_id == tenant.id, Category.status == CatalogueStatus.ACTIVE.value
                    )
                )
            ).all()
        }
        category_service = CategoryService(session, tenant.id)
        for name, description in CATEGORY_DESCRIPTIONS.items():
            if name not in categories:
                categories[name] = await category_service.create(
                    CategoryCreate(name=name, description=description, status=CatalogueStatus.ACTIVE)
                )

        existing = set(
            (await session.scalars(select(Product.slug).where(Product.tenant_id == tenant.id))).all()
        )
        products = ProductService(session, tenant.id)
        variants = VariantService(session, tenant.id)

        created = 0
        for demo in PRODUCTS:
            if demo.slug in existing:
                if refresh_images:
                    await _replace_images(session, tenant.id, demo)
                    print(f"images {demo.slug} (replaced with the placeholder)")
                else:
                    print(f"skip   {demo.slug} (already exists)")
                continue

            image_url = await store_image(tenant.id, "image/png", demo_images.render(*demo.picture))
            product = await products.create(
                ProductCreate(
                    category_id=categories[demo.category].id,
                    name=demo.name,
                    slug=demo.slug,
                    short_description=demo.blurb,
                    description=f"{demo.blurb} Sample product for the demo store's runway.",
                    brand=BRAND,
                    status=CatalogueStatus.ACTIVE,
                    is_featured=demo.featured,
                    seo_title=f"{demo.name} | {BRAND}",
                    seo_description=demo.blurb,
                    images=[ProductImageCreate(url=image_url, alt_text=demo.name, sort_order=0, is_primary=True)],
                )
            )
            for size in demo.sizes:
                await variants.create(
                    product.id,
                    VariantCreate(
                        sku=f"DEMO-{demo.sku}-{size}",
                        name=size,
                        price=Decimal(demo.price),
                        status=CatalogueStatus.ACTIVE,
                        options=[VariantOptionValue(name="Size", value=size)],
                        initial_quantity=STOCK_PER_SIZE,
                        low_stock_threshold=5,
                    ),
                )
            created += 1
            print(f"create {demo.slug} ({len(demo.sizes)} sizes)")

    await dispose_engine()
    print(f"Done: {created} created, {len(PRODUCTS) - created} skipped.")


async def _replace_images(session, tenant_id, demo: DemoProduct) -> None:
    product = await session.scalar(select(Product).where(Product.tenant_id == tenant_id, Product.slug == demo.slug))
    url = await store_image(tenant_id, "image/png", demo_images.render(*demo.picture))
    await session.execute(delete(ProductImage).where(ProductImage.tenant_id == tenant_id, ProductImage.product_id == product.id))
    session.add(ProductImage(tenant_id=tenant_id, product_id=product.id, url=url, alt_text=demo.name, sort_order=0, is_primary=True))
    await session.commit()


def main() -> None:
    import sys

    asyncio.run(seed_demo_store(refresh_images="--refresh-images" in sys.argv[1:]))


if __name__ == "__main__":
    main()
