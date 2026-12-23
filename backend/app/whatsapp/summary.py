"""The owner's daily summary, after 8 pm in India: today's orders, sales and low stock.

By email, and on WhatsApp too when that is switched on (free to the store). Every number
is counted from the store's own orders and stock.
"""

from __future__ import annotations

import uuid
from datetime import datetime, time, timezone

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalogue.models import InventoryItem, Product, ProductVariant
from app.core import flags
from app.core.config import get_settings
from app.dashboard.service import DEFAULT_LOW_STOCK_THRESHOLD
from app.integrations.order_sheets import is_sale
from app.lifecycle.service import IST
from app.orders.models import Order
from app.whatsapp import models as m
from app.whatsapp import service
from app.whatsapp.events import _brand, rupees
from app.whatsapp.templates import DAILY_SUMMARY

SEND_FROM = time(20)


def low_stock(tenant_id: uuid.UUID):
    """Products on sale with a size at or under its low-stock level, and how many are left (the dashboard's own rule)."""
    left = InventoryItem.available_quantity - InventoryItem.reserved_quantity
    level = case((InventoryItem.low_stock_threshold > 0, InventoryItem.low_stock_threshold), else_=DEFAULT_LOW_STOCK_THRESHOLD)
    return (
        select(Product.name, func.min(left).label("left"))
        .join(ProductVariant, (ProductVariant.product_id == Product.id) & (ProductVariant.tenant_id == Product.tenant_id))
        .join(InventoryItem, (InventoryItem.variant_id == ProductVariant.id) & (InventoryItem.tenant_id == ProductVariant.tenant_id))
        .where(Product.tenant_id == tenant_id, Product.status == "ACTIVE", left <= level)
        .group_by(Product.id, Product.name)
        .order_by(func.min(left), Product.name)
    )


async def figures(session: AsyncSession, tenant_id: uuid.UUID, now: datetime) -> dict:
    start = datetime.combine(now.astimezone(IST).date(), time.min, IST)
    orders, sales = (await session.execute(
        select(func.count(Order.id), func.coalesce(func.sum(Order.total_amount), 0))
        .where(Order.tenant_id == tenant_id, is_sale(), Order.created_at >= start, Order.created_at <= now)
    )).one()  # fmt: skip
    return {"orders": int(orders), "sales": sales, "low": [(r[0], int(r[1])) for r in (await session.execute(low_stock(tenant_id))).all()]}


async def send_all(session: AsyncSession, now: datetime | None = None) -> dict[str, int]:
    """Safe to repeat: one summary a day for each store. Commits."""
    from app.subscriptions.entitlements import is_basic

    now = now or datetime.now(timezone.utc)
    out = {"sent": 0, "failed": 0}
    if not flags.enabled(flags.PlatformFlag.DAILY_SUMMARY) or now.astimezone(IST).time() < SEND_FROM:
        return out
    ids = (await session.scalars(select(m.WhatsAppSettings.tenant_id).where(m.WhatsAppSettings.daily_summary))).all()
    for tenant_id in ids:
        try:
            if not await is_basic(session, tenant_id):
                out["sent"] += await _one(session, tenant_id, now)
            await session.commit()
        except Exception:  # noqa: BLE001
            await session.rollback()
            service.log.exception("daily summary failed", extra={"tenant_id": str(tenant_id)})
            out["failed"] += 1
    return out


async def _one(session: AsyncSession, tenant_id: uuid.UUID, now: datetime) -> bool:
    from app.notifications.client_notices import daily_summary

    tenant, _, brand = await _brand(session, tenant_id)
    f, local = await figures(session, tenant_id, now), now.astimezone(IST)
    day, sales = f"{local.day} {local:%B}", rupees(f["sales"], tenant.currency)
    sent = await daily_summary(session, tenant_id, brand, day, f["orders"], sales, f["low"], f"daily-summary:{tenant_id}:{local:%Y-%m-%d}")
    if await service.allowed(session, tenant_id):
        n = len(f["low"])
        await service.enqueue(
            session, tenant_id, template=DAILY_SUMMARY, kind=m.PLATFORM, to=await owner_phone(session, tenant_id), now=now,
            params=[brand, day, str(f["orders"]), sales, f"{n} product{'' if n == 1 else 's'}" if n else "none"],
            key=f"daily-summary:{tenant_id}:{local:%Y-%m-%d}", link=get_settings().console_base_url,
        )  # fmt: skip
    return sent


async def owner_phone(session: AsyncSession, tenant_id: uuid.UUID) -> str | None:
    from app.merchants.models import MerchantAccount
    from app.growth.router import _digits
    from app.tenants.models import Tenant

    phone = await session.scalar(select(MerchantAccount.phone).join(Tenant, Tenant.owner_account_id == MerchantAccount.id).where(Tenant.id == tenant_id))
    digits = _digits(phone)
    return f"+{digits}" if digits else None
