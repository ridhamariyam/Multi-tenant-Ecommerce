"""Fill a brand's store from its sign-up answers. Safe to run again: nothing is duplicated.

Settings (colours, logo, contact, delivery, COD) are overwritten from the answers;
categories, products and pages are added only when missing (by name / slug).
Products are added as drafts with one variant at the given price and no stock:
the team or the owner adds sizes and stock, then publishes them.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalogue.constants import CatalogueStatus
from app.catalogue.models import Category, Product
from app.catalogue.schemas import CategoryCreate, ProductCreate, ProductImageCreate, VariantCreate
from app.catalogue.service import CategoryService, ProductService, VariantService
from app.cms.constants import ContentStatus, PageType
from app.cms.models import ContentPage, SiteSettings
from app.cod.models import CodSettings
from app.core.slugs import slugify
from app.onboarding.models import StoreApplication
from app.pricing.models import ShippingSettings
from app.stores.models import Store
from app.tenants.models import Tenant

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _days(text: str) -> tuple[int, int] | None:
    numbers = [int(n) for n in re.findall(r"\d+", text or "")][:2]
    if not numbers:
        return None
    return (min(numbers), max(numbers))


def _pages(tenant: Tenant, look: dict, delivery: dict) -> dict[str, tuple[str, str, str]]:
    whatsapp = delivery.get("support_whatsapp") or ""
    contact = f"\n\nQuestions about an order? Message us on WhatsApp at {whatsapp}." if whatsapp else ""
    charge = Decimal(str(delivery.get("charge") or 0))
    cost = "Delivery is free." if charge == 0 else f"Delivery costs ₹{charge:,.0f} per order."
    cod = "Cash on delivery is available." if delivery.get("cod") else "All orders are paid online (UPI, card or net banking). Cash on delivery is not available."
    return {
        "about": ("About us", PageType.ABOUT.value, f"{look.get('about', '').strip()}\n\nVisit us: {delivery.get('address', '').strip()}"),
        # One page under the slug the storefront's footer and /policies/shipping-returns read.
        "shipping-returns": ("Delivery and returns", PageType.SHIPPING_POLICY.value,
                             f"## Where we deliver\n{delivery.get('area') or 'Across India'}.\n\n## Delivery charge\n{cost}\n\n"
                             f"## Delivery time\nOrders usually arrive in {delivery.get('days', '').strip()}.\n\n## Payment\n{cod}\n\n"
                             f"## Returns and exchanges\n{delivery.get('returns', '').strip().rstrip('.')}.{contact}"),
    }  # fmt: skip


async def apply(session: AsyncSession, tenant: Tenant, application: StoreApplication) -> None:
    answers = application.answers or {}
    shop, look = answers.get("shop") or {}, answers.get("look") or {}
    catalogue, delivery = answers.get("catalogue") or {}, answers.get("delivery") or {}
    tid = tenant.id

    store = await session.scalar(select(Store).where(Store.tenant_id == tid))
    if store is not None:
        if _HEX.match(look.get("color") or ""):
            store.primary_color = look["color"].upper()
            store.secondary_color = store.secondary_color or "#FFFFFF"
        if look.get("logo_url"):
            store.logo_url = look["logo_url"]
            store.favicon_url = store.favicon_url or look["logo_url"]

    site = await session.scalar(select(SiteSettings).where(SiteSettings.tenant_id == tid))
    if site is None:
        site = SiteSettings(tenant_id=tid, social_links={})
        session.add(site)
    site.tagline = (look.get("tagline") or "").strip()[:500] or site.tagline
    site.address = " ".join((delivery.get("address") or "").split())[:500] or site.address
    whatsapp = (delivery.get("support_whatsapp") or "").strip()
    if whatsapp:
        site.whatsapp_number = site.contact_phone = whatsapp[:30]
    instagram = (shop.get("instagram") or "").strip().split("?")[0]
    if instagram.startswith("https://"):
        site.social_links = {**(site.social_links or {}), "instagram": instagram}
    site.copyright_text = site.copyright_text or f"© {tenant.name}"

    cod = await session.scalar(select(CodSettings).where(CodSettings.tenant_id == tid))
    if cod is None:
        session.add(CodSettings(tenant_id=tid, is_enabled=bool(delivery.get("cod"))))
    else:
        cod.is_enabled = bool(delivery.get("cod"))
    charge = Decimal(str(delivery.get("charge") or 0)).quantize(Decimal("0.01"))
    ship = await session.scalar(select(ShippingSettings).where(ShippingSettings.tenant_id == tid))
    if ship is None:
        ship = ShippingSettings(tenant_id=tid, shipping_amount=charge, is_active=True)
        session.add(ship)
    ship.shipping_amount, ship.free_shipping_minimum, ship.is_active = charge, None, True
    days = _days(delivery.get("days") or "")
    if days:
        ship.min_delivery_days, ship.max_delivery_days = days

    have = set((await session.scalars(select(ContentPage.slug).where(ContentPage.tenant_id == tid))).all())
    for slug, (title, kind, body) in _pages(tenant, look, delivery).items():
        if slug not in have:
            session.add(ContentPage(tenant_id=tid, slug=slug, title=title, page_type=kind, body=body,
                                    status=ContentStatus.PUBLISHED.value, published_at=datetime.now(timezone.utc)))  # fmt: skip
    await session.commit()

    categories = {c.name.lower(): c for c in (await session.scalars(select(Category).where(Category.tenant_id == tid))).all()}
    for name in [c.strip() for c in catalogue.get("categories") or [] if isinstance(c, str) and c.strip()]:
        if name.lower() not in categories:
            categories[name.lower()] = await CategoryService(session, tid).create(CategoryCreate(name=name[:150], status=CatalogueStatus.ACTIVE))

    existing = {n.lower() for n in (await session.scalars(select(Product.name).where(Product.tenant_id == tid))).all()}
    fallback = next(iter(categories.values()), None)
    for n, item in enumerate(catalogue.get("products") or []):
        name = (item.get("name") or "").strip()
        if not name or name.lower() in existing or fallback is None:
            continue
        category = categories.get((item.get("category") or "").strip().lower(), fallback)
        product = await ProductService(session, tid).create(ProductCreate(
            category_id=category.id, name=name[:200], brand=tenant.name, status=CatalogueStatus.DRAFT,
            images=[ProductImageCreate(url=item["photo_url"], alt_text=name[:200], is_primary=True)],
        ))  # fmt: skip
        await VariantService(session, tid).create(product.id, VariantCreate(
            sku=f"{slugify(name, 20, fallback='item').upper()}-{n + 1}", name="Standard",
            price=Decimal(str(item["price"])).quantize(Decimal("0.01")), status=CatalogueStatus.ACTIVE,
        ))  # fmt: skip
        existing.add(name.lower())

    application.set_up_at = datetime.now(timezone.utc)
    await session.commit()
