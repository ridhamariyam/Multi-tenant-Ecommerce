"""The demo store: Nila Studio, on the Classic template (demo.ecommee.online).

Creates (or tops up) a brand with the slug and subdomain "demo": five
products in three categories (shirts, tops, dresses), each with its own
photographs, homepage banners (the first one a video), a lookbook, the
announcement bar and contact details, cash on delivery switched on, delivery
free from Rs 1,499 (as the announcement bar says), and its own privacy, terms
and shipping/exchange pages. The photos and the video live in
app/commands/demo_media (see app.commands.demo_photos). The brand is on the
internal PLATFORM plan and published.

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
from app.catalogue.schemas import (
    CategoryCreate,
    ProductCreate,
    ProductImageCreate,
    VariantCreate,
    VariantOptionValue,
)
from app.catalogue.service import CategoryService, ProductService, VariantService
from app.catalogue.uploads import store_image
from app.cms.constants import ContentStatus, PageType, SectionType
from app.cms.models import ContentPage, HomeSection, SiteSettings
from app.cod.models import CodSettings
from app.commands import demo_photos as photos
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, dispose_engine
from app.core.storage import get_storage, upload_key
from app.looks.models import Look, LookItem
from app.merchants.models import MerchantAccount
from app.pricing.models import ShippingSettings
from app.stores.models import Store
from app.subscriptions.constants import SubscriptionStatus
from app.subscriptions.service import SubscriptionService
from app.tenants.models import Tenant

SLUG = "demo"
NAME = "Nila Studio"
OWNER_EMAIL = "demo-owner@ecomme.invalid"
DESCRIPTION = (
    "A sample store on Ecomme: relaxed cotton shirts, tops and dresses in checks and stripes, "
    "with cash on delivery across India."
)
SIZES = ["XS", "S", "M", "L", "XL"]
STOCK = 20


@dataclass(frozen=True)
class Sample:
    slug: str
    name: str
    category: str
    blurb: str
    price: str
    photos: list[str]  # files in demo_media, the first is the main picture
    featured: bool = False


CATEGORIES = {
    "Shirts": "Oversized and relaxed shirts in woven stripes.",
    "Tops": "Light, gathered tops for warm days.",
    "Dresses": "Easy dresses with pockets.",
}

PRODUCTS: list[Sample] = [
    Sample("olive-check-shirt-dress", "Olive Check Shirt Dress", "Dresses",
           "Handwoven olive check with lilac lines, a gathered yoke and button front.",
           "2890.00", ["dress-1-a.jpg", "dress-1-b.jpg"], True),
    Sample("moss-stripe-oversized-shirt", "Moss Stripe Oversized Shirt", "Shirts",
           "Crinkled cotton in moss stripes, dropped shoulders and full sleeves.",
           "1990.00", ["shirt-1-b.jpg", "shirt-1-a.jpg", "shirt-1-c.jpg"], True),
    Sample("cocoa-stripe-loop-shirt", "Cocoa Stripe Loop-Button Shirt", "Shirts",
           "Cocoa and cream stripes with knotted loop buttons down the front.",
           "2190.00", ["shirt-2-b.jpg", "shirt-2-a.jpg"], True),
    Sample("lemon-stripe-loop-shirt", "Lemon Stripe Loop-Button Shirt", "Shirts",
           "The loop-button shirt in lemon and teal stripes.",
           "2190.00", ["shirt-2-c.jpg"]),
    Sample("madder-check-smock-top", "Madder Check Smock Top", "Tops",
           "Soft madder-red check, gathered neckline with tassel ties and blouson sleeves.",
           "1690.00", ["top-1-a.jpg", "top-1-b.jpg", "top-1-c.jpg"], True),
]  # fmt: skip

FREE_DELIVERY_FROM = Decimal("1499.00")
DELIVERY_CHARGE = Decimal("100.00")

_SAMPLE = "_This is a sample store on Ecomme, made for demonstrations. Orders placed here are not delivered._"

# slug -> (title, page type, Markdown). The storefront prefers a store's own
# published page over its default wording, so these are what the demo shows.
POLICIES: dict[str, tuple[str, str, str]] = {
    "privacy": ("Privacy policy", PageType.PRIVACY_POLICY.value, f"""{_SAMPLE}

## What we collect
Your name, phone number, delivery address and, if you give one, your email address, when you place an order.

## How we use it
To deliver your order, send you updates about it, handle exchanges and keep the records the law requires.

## Who we share it with
Only the courier that delivers your order. We do not sell your details.

## Questions
Write to us through the Contact page."""),
    "terms": ("Terms and conditions", PageType.TERMS.value, f"""{_SAMPLE}

## Orders
An order is confirmed once we accept it. If an item turns out to be unavailable, we cancel the order and tell you.

## Prices and payment
Prices are in Indian rupees and include taxes. You pay in cash (or UPI to the courier) when the order is delivered.

## Contact
Questions about these terms can be sent through the Contact page."""),
    "shipping-returns": ("Shipping and exchanges", PageType.RETURN_POLICY.value, f"""{_SAMPLE}

## Delivery
We deliver across India. Orders are dispatched within 2 working days and usually arrive in 3 to 7 working days.
Delivery is free on orders of Rs 1,499 or more; below that it costs Rs 100.

## Cash on delivery
Every order is paid in cash (or UPI to the courier) on delivery.

## Exchanges
Unworn items with tags on can be exchanged for another size or colour within 7 days of delivery. Write to us through
the Contact page with your order number.

## Refunds
We do not take returns for a refund. If an item arrives damaged, tell us within 48 hours of delivery with a photo and
we replace it or refund it in full."""),
}

# Homepage banners: (desktop photos, phone photo, heading, text, link, button). The first
# one plays the hero video, with its first frame as the picture until it loads.
VIDEO = "hero.mp4"
VIDEO_POSTER = "hero-poster.jpg"
BANNERS = [
    (None, None, "New season, checks and stripes", "Woven cotton shirts, tops and dresses.", "/products", "Shop Now"),
    (["shirt-2-a.jpg", "shirt-1-a.jpg", "shirt-2-c.jpg", "shirt-1-b.jpg"], "shirt-2-c.jpg",
     "The shirt edit", "Oversized fits with loop buttons and woven stripes.", "/collections/shirts", "Shop Shirts"),
    (["top-1-a.jpg", "top-1-c.jpg", "dress-1-a.jpg", "dress-1-b.jpg"], "top-1-a.jpg",
     "Tops and dresses", "Madder and olive checks, made for warm days.", "/collections/tops", "Shop Tops"),
]  # fmt: skip
LOOK_PHOTOS = ["shirt-2-a.jpg", "top-1-a.jpg"]
LOOK_PINS = [("cocoa-stripe-loop-shirt", 0.25, 0.45), ("madder-check-smock-top", 0.75, 0.5)]


async def _owner(session) -> MerchantAccount:
    account = await session.scalar(select(MerchantAccount).where(MerchantAccount.email == OWNER_EMAIL))
    if account is None:
        # Nobody signs in as the demo owner: a random password nobody knows.
        account = MerchantAccount(email=OWNER_EMAIL, name="Demo owner", password_hash=await hash_password(secrets.token_urlsafe(32)))
        session.add(account)
        await session.flush()
    return account


async def _image(tenant_id, data: bytes) -> str:
    return await store_image(tenant_id, "image/jpeg", data)


async def _video(tenant_id, data: bytes) -> str:
    return await get_storage().save(data, key=upload_key(tenant_id, ".mp4"), content_type="video/mp4")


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


async def store_rules(session, tenant_id) -> None:
    """Cash on delivery on, and delivery free from FREE_DELIVERY_FROM (what the announcement bar promises)."""
    cod = await session.scalar(select(CodSettings).where(CodSettings.tenant_id == tenant_id))
    if cod is None:
        session.add(CodSettings(tenant_id=tenant_id, is_enabled=True))
    else:
        cod.is_enabled = True
    shipping = await session.scalar(select(ShippingSettings).where(ShippingSettings.tenant_id == tenant_id))
    if shipping is None:
        session.add(ShippingSettings(tenant_id=tenant_id, shipping_amount=DELIVERY_CHARGE, free_shipping_minimum=FREE_DELIVERY_FROM))
    else:
        shipping.shipping_amount, shipping.free_shipping_minimum, shipping.is_active = DELIVERY_CHARGE, FREE_DELIVERY_FROM, True
    await session.commit()


async def policy_pages(session, tenant_id) -> list[str]:
    """Publish the demo's policy pages that are missing; returns the slugs created."""
    have = set((await session.scalars(select(ContentPage.slug).where(ContentPage.tenant_id == tenant_id))).all())
    created = []
    for slug, (title, page_type, body) in POLICIES.items():
        if slug in have:
            continue
        session.add(ContentPage(
            tenant_id=tenant_id, slug=slug, title=title, page_type=page_type, body=body,
            status=ContentStatus.PUBLISHED.value, published_at=datetime.now(timezone.utc),
        ))  # fmt: skip
        created.append(slug)
    await session.commit()
    return created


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
            # Only for a new brand: a later top-up keeps any change made during a demo.
            await store_rules(session, tenant.id)
            print(f"brand  {NAME} ({SLUG})")
        tid = tenant.id

        store = await session.scalar(select(Store).where(Store.tenant_id == tid))
        if not store.published:
            store.published, store.published_at = True, datetime.now(timezone.utc)

        site = await session.scalar(select(SiteSettings).where(SiteSettings.tenant_id == tid))
        if site is None:
            site = SiteSettings(tenant_id=tid, social_links={})
            session.add(site)
        site.tagline = site.tagline or "Woven cotton shirts, tops and dresses, delivered across India."
        site.address = site.address or "Sample address, Bengaluru"
        site.announcement_text = site.announcement_text or "Free shipping on orders over ₹1,499 · Cash on delivery available"
        site.announcement_link = site.announcement_link or "/products"
        if whatsapp:
            site.whatsapp_number = whatsapp
        if instagram:
            site.social_links = {**(site.social_links or {}), "instagram": instagram}
        await session.commit()

        for slug in await policy_pages(session, tid):
            print(f"create policy page {slug}")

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
            images = [
                ProductImageCreate(url=await _image(tid, photos.read(name)), alt_text=sample.name, sort_order=n, is_primary=n == 0)
                for n, name in enumerate(sample.photos)
            ]
            product = await products.create(
                ProductCreate(
                    category_id=categories[sample.category].id, name=sample.name, slug=sample.slug,
                    short_description=sample.blurb, description=f"{sample.blurb} A sample product in the Ecomme demo store.",
                    brand=NAME, status=CatalogueStatus.ACTIVE, is_featured=sample.featured, images=images,
                )
            )  # fmt: skip
            for size in SIZES:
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
            for desktop, phone, heading, text, link, cta in BANNERS:
                if desktop is None:
                    poster = await _image(tid, photos.read(VIDEO_POSTER))
                    item = {"image_url": poster, "mobile_image_url": None, "video_url": await _video(tid, photos.read(VIDEO))}
                else:
                    item = {
                        "image_url": await _image(tid, photos.panels(desktop, width=1800, height=520)),
                        "mobile_image_url": await _image(tid, photos.panels([phone], width=800, height=1000)),
                    }
                items.append({**item, "heading": heading, "text": text, "link_url": link, "cta_label": cta, "alt_text": ""})
            session.add(HomeSection(tenant_id=tid, section_type=SectionType.HERO_BANNER.value, title="Homepage banners",
                                    is_active=True, position=0, items=items))  # fmt: skip
            await session.commit()
            print("create homepage banners")

        if await session.scalar(select(Look.id).where(Look.tenant_id == tid)) is None:
            from app.looks.router import _cover_asset

            cover_url = await _image(tid, photos.panels(LOOK_PHOTOS, width=1016, height=978))
            look = Look(tenant_id=tid, title="Stripes meet checks", slug="stripes-meet-checks", status="DRAFT")
            session.add(look)
            await session.flush()
            look.cover_asset_id = await _cover_asset(session, tid, cover_url)
            for position, (slug, x, y) in enumerate(LOOK_PINS):
                session.add(LookItem(tenant_id=tid, look_id=look.id, product_id=existing[slug].id, position=position, hotspot_x=x, hotspot_y=y))
            look.status, look.published_at = "PUBLISHED", datetime.now(timezone.utc)
            await session.commit()
            print("create lookbook 'Stripes meet checks'")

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
