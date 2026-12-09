"""The demo boutique: a sample Kerala store on the Classic template (demo.ecommee.online).

Creates (or tops up) a brand with the slug and subdomain "demo": twelve
sample products in six categories, three homepage banners, a lookbook, the
announcement bar and contact details. Every picture is drawn locally
(app.commands.boutique_images) and marked SAMPLE: no photos, nothing of
anybody else's. The brand is on the internal PLATFORM plan and published.

There are no sample reviews: the testimonials section shows real ones only.

Idempotent: what already exists is left alone.

--reset puts the demo back exactly as seeded: it deletes the demo brand and
everything in it (orders, shoppers, carts, edits made during a sales demo;
every brand table cascades from the brand) and seeds it again. It only ever
touches the brand with slug "demo" owned by the demo owner account, so a real
brand that happened to take the "demo" address is never deleted. Runs in
production too (demo.ecommee.online).

    docker exec tws_ec2_api python -m app.commands.demo_boutique
    python -m app.commands.demo_boutique --reset
    # optional: --whatsapp +91XXXXXXXXXX --instagram https://instagram.com/<handle>
"""

from __future__ import annotations

import argparse
import asyncio
import secrets
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import delete, select

from app.auth.security import hash_password
from app.brands.schemas import BrandRegister
from app.brands.service import BrandService
from app.catalogue.constants import CatalogueStatus
from app.catalogue.models import Category, Product
from app.catalogue.schemas import CategoryCreate, ProductCreate, ProductImageCreate, VariantCreate, VariantOptionValue
from app.catalogue.service import CategoryService, ProductService, VariantService
from app.catalogue.uploads import store_image
from app.cms.constants import SectionType
from app.cms.models import HomeSection, SiteSettings
from app.commands import boutique_images as draw
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, dispose_engine
from app.looks.models import Look, LookItem
from app.merchants.models import MerchantAccount
from app.stores.models import Store
from app.subscriptions.constants import SubscriptionStatus
from app.subscriptions.service import SubscriptionService
from app.tenants.models import Tenant

SLUG = "demo"
NAME = "Nila Boutique"
OWNER_EMAIL = "demo-owner@ecomme.invalid"
DESCRIPTION = (
    "A sample Kerala boutique on Ecomme: kasavu sarees, kurta sets, set mundu and "
    "temple-style jewellery, with cash on delivery across India."
)
SIZES = ["S", "M", "L", "XL"]
FREE = ["Free size"]
STOCK = 20


@dataclass(frozen=True)
class Sample:
    slug: str
    name: str
    category: str
    blurb: str
    price: str
    picture: tuple[str, str]  # boutique_images shape and colour
    sizes: list[str]
    featured: bool = False


CATEGORIES = {
    "Sarees": "Kasavu and handloom sarees.",
    "Kurta sets": "Everyday and festive kurta sets.",
    "Set mundu": "Two-piece Kerala set mundu.",
    "Dupattas": "Light dupattas with woven borders.",
    "Jewellery": "Temple-style earrings and bags.",
    "Kids": "Festive wear for little ones.",
}

PRODUCTS: list[Sample] = [
    Sample("kasavu-tissue-saree", "Kasavu Tissue Saree", "Sarees", "Cream tissue saree with a broad gold border.",
           "4499.00", ("saree", "#d9c39a"), FREE, True),
    Sample("maroon-border-saree", "Maroon Border Saree", "Sarees", "Off-white handloom saree, maroon and gold border.",
           "3899.00", ("saree", "#7b2331"), FREE, True),
    Sample("peacock-silk-saree", "Peacock Silk Saree", "Sarees", "Soft silk saree in peacock green.",
           "6299.00", ("saree", "#1f5f5b"), FREE),
    Sample("mint-cotton-kurta-set", "Mint Cotton Kurta Set", "Kurta sets", "Straight kurta with pants, mint cotton.",
           "1899.00", ("kurta", "#6fa596"), SIZES, True),
    Sample("mustard-festive-kurta", "Mustard Festive Kurta", "Kurta sets", "A-line kurta with a gold hem.",
           "2299.00", ("kurta", "#c98f2b"), SIZES, True),
    Sample("indigo-block-kurta", "Indigo Block Kurta", "Kurta sets", "Hand-block printed indigo kurta.",
           "1699.00", ("kurta", "#2e3f73"), SIZES),
    Sample("classic-set-mundu", "Classic Set Mundu", "Set mundu", "Two-piece set mundu with a fine kasavu line.",
           "2499.00", ("mundu", "#efe3c8"), FREE, True),
    Sample("green-border-set-mundu", "Green Border Set Mundu", "Set mundu", "Set mundu with a green and gold border.",
           "2799.00", ("mundu", "#e8dcc0"), FREE),
    Sample("rose-chiffon-dupatta", "Rose Chiffon Dupatta", "Dupattas", "Light chiffon dupatta, woven border.",
           "899.00", ("dupatta", "#c9707c"), FREE),
    Sample("temple-jhumka", "Temple Jhumka", "Jewellery", "Gold-tone jhumkas with a bead fringe.",
           "749.00", ("jhumka", "#8a2b3a"), FREE, True),
    Sample("silk-potli-bag", "Silk Potli Bag", "Jewellery", "Drawstring potli in raw silk.",
           "1199.00", ("potli", "#7a3f8f"), FREE),
    Sample("girls-pattu-frock", "Girls' Pattu Frock", "Kids", "Silk frock with a gold hem, ages 2 to 8.",
           "1599.00", ("frock", "#b33a4a"), ["2-3Y", "4-5Y", "6-7Y", "8Y"], True),
]  # fmt: skip

BANNERS = [
    ("#7b2331", "saree", "The Onam edit", "Kasavu sarees and set mundu, woven in Kerala.", "/collections/sarees", "Shop sarees"),
    ("#1f5f5b", "kurta", "Everyday kurta sets", "Breathable cotton for long Kerala days.", "/collections/kurta-sets", "Shop kurtas"),
    ("#8a5a1f", "jhumka", "Finish the look", "Temple-style jhumkas and silk potlis.", "/collections/jewellery", "Shop jewellery"),
]


async def _owner(session) -> MerchantAccount:
    account = await session.scalar(select(MerchantAccount).where(MerchantAccount.email == OWNER_EMAIL))
    if account is None:
        # Nobody signs in as the demo owner: a random password nobody knows.
        account = MerchantAccount(email=OWNER_EMAIL, name="Demo owner", password_hash=await hash_password(secrets.token_urlsafe(32)))
        session.add(account)
        await session.flush()
    return account


async def _image(tenant_id, data: bytes) -> str:
    return await store_image(tenant_id, "image/png", data)


class NotTheDemoBrand(RuntimeError):
    """The "demo" address belongs to a real brand: nothing is touched."""


async def reset(session) -> bool:
    """Delete the demo brand (and, by cascade, everything in it) so seed() starts afresh.

    Returns whether a demo brand was deleted. Raises NotTheDemoBrand, touching
    nothing, if the "demo" brand isn't owned by the demo owner account.
    """
    tenant = await session.scalar(select(Tenant).where(Tenant.slug == SLUG))
    if tenant is None:
        return False
    owner = await session.scalar(select(MerchantAccount).where(MerchantAccount.email == OWNER_EMAIL))
    if owner is None or tenant.owner_account_id != owner.id:
        raise NotTheDemoBrand(f'The brand at "{SLUG}" ({tenant.name}) is not the demo boutique: refusing to delete it')
    name, tenant_id = tenant.name, tenant.id
    session.expunge(tenant)
    # A plain DELETE: the database's ON DELETE CASCADE removes every brand row.
    await session.execute(delete(Tenant).where(Tenant.id == tenant_id))
    await session.commit()
    print(f"reset  deleted {name} ({SLUG}) and everything in it")
    return True


async def seed(*, whatsapp: str | None, instagram: str | None) -> None:
    async with AsyncSessionLocal() as session:
        tenant = await session.scalar(select(Tenant).where(Tenant.slug == SLUG))
        if tenant is None:
            account = await _owner(session)
            await session.commit()
            await BrandService(session, account).register(BrandRegister(name=NAME, slug=SLUG, subdomain=SLUG, description=DESCRIPTION))
            tenant = await session.scalar(select(Tenant).where(Tenant.slug == SLUG))
            await SubscriptionService(session, tenant.id).change_plan("PLATFORM", SubscriptionStatus.ACTIVE)
            await session.commit()
            print(f"brand  {NAME} ({SLUG})")
        tid = tenant.id

        store = await session.scalar(select(Store).where(Store.tenant_id == tid))
        if not store.published:
            store.published, store.published_at = True, datetime.now(timezone.utc)

        site = await session.scalar(select(SiteSettings).where(SiteSettings.tenant_id == tid))
        if site is None:
            site = SiteSettings(tenant_id=tid, social_links={})
            session.add(site)
        site.tagline = site.tagline or "Handloom and festive wear from Kerala, delivered across India."
        site.address = site.address or "Sample address, Kochi, Kerala"
        site.announcement_text = site.announcement_text or "Free shipping on orders over ₹1,499 · Cash on delivery available"
        site.announcement_link = site.announcement_link or "/products"
        if whatsapp:
            site.whatsapp_number = whatsapp
        if instagram:
            site.social_links = {**(site.social_links or {}), "instagram": instagram}
        await session.commit()

        categories = {c.name: c for c in (await session.scalars(select(Category).where(Category.tenant_id == tid))).all()}
        for name, description in CATEGORIES.items():
            if name not in categories:
                categories[name] = await CategoryService(session, tid).create(
                    CategoryCreate(name=name, description=description, status=CatalogueStatus.ACTIVE)
                )

        existing = {p.slug: p for p in (await session.scalars(select(Product).where(Product.tenant_id == tid))).all()}
        products, variants = ProductService(session, tid), VariantService(session, tid)
        for i, sample in enumerate(PRODUCTS):
            if sample.slug in existing:
                continue
            url = await _image(tid, draw.garment(*sample.picture))
            product = await products.create(
                ProductCreate(
                    category_id=categories[sample.category].id, name=sample.name, slug=sample.slug,
                    short_description=sample.blurb, description=f"{sample.blurb} A sample product in the Ecomme demo store.",
                    brand=NAME, status=CatalogueStatus.ACTIVE, is_featured=sample.featured,
                    images=[ProductImageCreate(url=url, alt_text=sample.name, sort_order=0, is_primary=True)],
                )
            )  # fmt: skip
            for size in sample.sizes:
                await variants.create(
                    product.id,
                    VariantCreate(
                        sku=f"NILA-{i + 1:02d}-{size.replace(' ', '').upper()}", name=size, price=Decimal(sample.price),
                        status=CatalogueStatus.ACTIVE, options=[VariantOptionValue(name="Size", value=size)],
                        initial_quantity=STOCK, low_stock_threshold=3,
                    ),
                )  # fmt: skip
            existing[sample.slug] = product
            print(f"create {sample.slug}")

        if await session.scalar(select(HomeSection.id).where(HomeSection.tenant_id == tid, HomeSection.section_type == SectionType.HERO_BANNER.value)) is None:
            items = []
            for colour, kind, heading, text, link, cta in BANNERS:
                items.append({
                    "image_url": await _image(tid, draw.banner(colour, kind, width=1600, height=700)),
                    "mobile_image_url": await _image(tid, draw.banner(colour, kind, width=800, height=1000)),
                    "heading": heading, "text": text, "link_url": link, "cta_label": cta, "alt_text": "",
                })  # fmt: skip
            session.add(HomeSection(tenant_id=tid, section_type=SectionType.HERO_BANNER.value, title="Homepage banners",
                                    is_active=True, position=0, items=items))  # fmt: skip
            await session.commit()
            print("create homepage banners")

        if await session.scalar(select(Look.id).where(Look.tenant_id == tid)) is None:
            from app.looks.router import _cover_asset

            cover_url = await _image(tid, draw.banner("#b0874a", "saree", width=800, height=1000))
            look = Look(tenant_id=tid, title="Onam morning", slug="onam-morning", status="DRAFT")
            session.add(look)
            await session.flush()
            look.cover_asset_id = await _cover_asset(session, tid, cover_url)
            pins = [("kasavu-tissue-saree", 0.5, 0.42), ("temple-jhumka", 0.38, 0.2), ("silk-potli-bag", 0.66, 0.7)]
            for position, (slug, x, y) in enumerate(pins):
                session.add(LookItem(tenant_id=tid, look_id=look.id, product_id=existing[slug].id, position=position, hotspot_x=x, hotspot_y=y))
            look.status, look.published_at = "PUBLISHED", datetime.now(timezone.utc)
            await session.commit()
            print("create lookbook 'Onam morning'")

    await dispose_engine()
    root = get_settings().platform_root_domain
    print(f"Done. Open http://{SLUG}.localhost:3000" if root == "localhost" else f"Done. Open https://{SLUG}.{root}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--whatsapp", help="WhatsApp number for the floating button (leave out for none)")
    parser.add_argument("--instagram", help="Instagram profile URL for the Instagram section (leave out for none)")
    parser.add_argument("--reset", action="store_true", help="Delete the demo brand and everything in it, then seed it again")
    args = parser.parse_args()

    async def run() -> None:
        if args.reset:
            async with AsyncSessionLocal() as session:
                await reset(session)
        await seed(whatsapp=args.whatsapp, instagram=args.instagram)

    asyncio.run(run())


if __name__ == "__main__":
    main()
