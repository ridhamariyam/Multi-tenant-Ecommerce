"""The brand's setup checklist: everything a store needs to take real orders.

Each item is computed from the brand's own data (nothing is stored), says
whether it is required to sell, and names the console screen that completes it.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalogue.constants import CatalogueStatus
from app.catalogue.models import Product
from app.cms.models import SiteSettings
from app.cod.models import CodSettings
from app.core import flags
from app.payments import gateway
from app.pricing.models import GstSettings, ShippingSettings, TaxRateConfiguration, TaxSettings
from app.shipments import accounts as courier_accounts
from app.shipments import shiprocket
from app.shipments.models import ShippingProviderSettings
from app.stores.models import Store
from app.subscriptions.constants import SubscriptionStatus
from app.subscriptions.models import BrandSubscription
from app.subscriptions.entitlements import gst_allowed
from app.subscriptions.service import in_setup, lapsed
from app.tenants.models import Tenant, TenantDomain


@dataclass
class SetupItem:
    key: str
    group: str
    title: str
    detail: str
    done: bool
    required: bool
    path: str  # console screen that completes it


async def checklist(session: AsyncSession, tenant: Tenant) -> list[SetupItem]:
    tid = tenant.id

    async def one(model, *where):
        return await session.scalar(select(model).where(model.tenant_id == tid, *where))

    store = await one(Store)
    site = await one(SiteSettings)
    gst = await one(GstSettings)
    tax = await one(TaxSettings)
    shipping = await one(ShippingSettings)
    cod = await one(CodSettings)
    provider = await one(ShippingProviderSettings)
    sub = await one(BrandSubscription)
    rates = await session.scalar(
        select(func.count()).select_from(TaxRateConfiguration).where(
            TaxRateConfiguration.tenant_id == tid, TaxRateConfiguration.status == "ACTIVE",
            TaxRateConfiguration.ca_confirmed.is_(True),
        )
    )  # fmt: skip
    products = await session.scalar(
        select(func.count()).select_from(Product).where(
            Product.tenant_id == tid, Product.status == CatalogueStatus.ACTIVE.value
        )
    )
    domains = await session.scalar(
        select(func.count()).select_from(TenantDomain).where(
            TenantDomain.tenant_id == tid, TenantDomain.verified_at.is_not(None)
        )
    )
    online = await gateway.public_key_id(session, tid) is not None
    await courier_accounts.prime(session, tid)
    courier = shiprocket.is_configured(tid)
    cod_on = bool(cod and cod.is_enabled)
    logo = bool((store and store.logo_url) or tenant.logo_url or (site and site.logo_url))
    contact = bool(site and site.contact_email and site.contact_phone)
    paid = bool(sub) and sub.billing_provider == "razorpay" and not lapsed(sub)
    comped = bool(sub) and sub.billing_provider == "manual" and sub.status == SubscriptionStatus.ACTIVE.value
    from app.subscriptions.payments import prepaid_payment

    prepaid = await prepaid_payment(session, tid) is not None  # paid at sign-up, starts at go-live

    items = [
        SetupItem("branding", "Store", "Logo and colours",
                  "Your logo, favicon and brand colours on the storefront.", logo, False, "/store"),
        SetupItem("contact", "Store", "Customer contact details",
                  "Support email and phone shown to shoppers and used as the reply-to on order emails.",
                  contact, True, "/cms"),
        SetupItem("products", "Catalogue", "At least one live product",
                  "Add products with photos, sizes, prices and stock, and set them to Active.",
                  bool(products), True, "/products"),
        SetupItem("gst", "Tax & invoicing", "GST details approved",
                  "GSTIN, legal name and address for tax invoices, confirmed by your CA.",
                  bool(gst and gst.configuration_status == "ACTIVE"), True, "/gst"),
        SetupItem("tax_rates", "Tax & invoicing", "HSN codes and GST rates",
                  "An HSN code on every product or its category, and a CA-confirmed GST rate; checkout refuses items without an HSN code.",
                  bool(rates), True, "/gst"),
        SetupItem("charges_tax", "Tax & invoicing", "Tax on shipping/COD charges",
                  "The GST rate on delivery and COD charges, confirmed by your CA.",
                  bool(tax and tax.confirmed_by_ca), True, "/gst"),
        SetupItem("delivery", "Delivery", "Delivery charges and times",
                  "Shipping fee, free-shipping minimum and delivery days (new stores start with defaults: review them).",
                  bool(shipping and shipping.is_active), True, "/delivery"),
        SetupItem("payments", "Payments", "Online payments (Razorpay)",
                  "Connect your own Razorpay account: Key Id, Key Secret and webhook secret. "
                  "Shoppers then pay you directly by UPI, cards and net banking.",
                  online, not cod_on, "/integrations"),
        SetupItem("cod", "Payments", "Cash on delivery",
                  "Turn COD on or off and set its order limits.", cod_on, not online, "/cod"),
        SetupItem("shiprocket", "Delivery", "Courier account (Shiprocket)",
                  "Connect your Shiprocket API user to book couriers, print labels and track parcels.",
                  courier, False, "/delivery"),
        SetupItem("pickup", "Delivery", "Pickup address for couriers",
                  "Your Shiprocket pickup location and PIN code; needed before shipments can be booked.",
                  bool(provider and provider.is_enabled and provider.pickup_location), False, "/delivery"),
        SetupItem("domain", "Store", "Your own domain",
                  "Optional: serve the store at shop.yourbrand.com.", bool(domains), False, "/store"),
        SetupItem("plan", "Plan", "Plan paid",
                  ("Your first month is paid. It starts when your store goes live." if prepaid
                   else "Your first month is paid after you review your finished store.")
                  if in_setup(sub) else "Choose Basic or Pro and pay when you're ready. Your store stays private until then.",
                  paid or comped or prepaid, True, "/billing"),
        SetupItem("publish", "Store", "Store published",
                  "Make the storefront public once the items above are done.",
                  bool(store and store.published), True, "/store"),
    ]  # fmt: skip
    if not flags.enabled(flags.PlatformFlag.SHIPROCKET):  # parked: merchants use their own courier
        items = [i for i in items if i.key not in ("shiprocket", "pickup")]
    # Not GST registered (always so on Basic): no tax, nothing to set up.
    if not (gst and gst.gst_enabled) or not await gst_allowed(session, tid):
        items = [i for i in items if i.group != "Tax & invoicing"]
    return items


def summary(items: list[SetupItem]) -> dict:
    required = [i for i in items if i.required]
    return {
        "items": [asdict(i) for i in items],
        "required_done": sum(1 for i in required if i.done),
        "required_total": len(required),
        "ready_to_sell": all(i.done for i in required if i.key not in ("plan", "publish")),
    }


async def for_tenant(session: AsyncSession, tenant_id: uuid.UUID) -> dict:
    tenant = await session.get(Tenant, tenant_id)
    return summary(await checklist(session, tenant))
