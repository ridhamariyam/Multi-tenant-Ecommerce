"""GST invoice numbers in order, one series for each store and financial year (April to March).

    INV-2627-00001, INV-2627-00002, ...

A number is given once, when the parcel is packed or the invoice is first opened, whichever
is first, and never changes or gets reused. Orders from before a store started numbering keep
the number they had. A store without a GSTIN, or not charging GST, gives a simple bill with the order's own number.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import flags
from app.core.database import AsyncSessionLocal
from app.lifecycle.service import IST
from app.orders.constants import OrderStatus
from app.orders.models import Order, OrderInvoice, OrderItem
from app.orders.schemas import InvoiceRead
from app.pricing.constants import TaxSource
from app.pricing.models import GstSettings
from app.tenants.models import Tenant

MOST = 16  # GST rules: an invoice number has at most 16 characters
DISPATCHED = (OrderStatus.PACKED.value, OrderStatus.SHIPPED.value, OrderStatus.OUT_FOR_DELIVERY.value, OrderStatus.DELIVERED.value)


def financial_year(day: date) -> str:
    start = day.year if day.month >= 4 else day.year - 1
    return f"{start % 100:02d}{(start + 1) % 100:02d}"


def label(prefix: str, year: str, number: int) -> str:
    tail = f"{year}-{number:05d}"
    return f"{prefix[: MOST - len(tail)]}{tail}"


async def _number(session: AsyncSession, order: Order, now: datetime) -> OrderInvoice | None:
    """The order's invoice number, giving it the next one if it has none. Commits when it gives one."""
    found = await session.scalar(select(OrderInvoice).where(OrderInvoice.order_id == order.id))
    if found is not None:
        return found
    # The store's settings row is the queue: one number at a time, so none is skipped or repeated.
    gst = await session.scalar(
        select(GstSettings).where(GstSettings.tenant_id == order.tenant_id).with_for_update().execution_options(populate_existing=True)
    )
    if gst is None:
        return None
    if gst.invoices_numbered_from is None:
        gst.invoices_numbered_from = now
    if order.created_at < gst.invoices_numbered_from:
        await session.commit()
        return None
    found = await session.scalar(select(OrderInvoice).where(OrderInvoice.order_id == order.id))
    if found is None:
        day = now.astimezone(IST).date()
        year = financial_year(day)
        last = await session.scalar(select(func.max(OrderInvoice.number)).where(OrderInvoice.tenant_id == order.tenant_id, OrderInvoice.financial_year == year))
        number = (last or 0) + 1
        found = await session.scalar(
            insert(OrderInvoice)
            .values(id=uuid.uuid4(), tenant_id=order.tenant_id, order_id=order.id, financial_year=year, number=number,
                    label=label(order.invoice_prefix or gst.invoice_prefix, year, number), issued_on=day)
            .returning(OrderInvoice)
        )  # fmt: skip
    await session.commit()
    return found


async def finish(session: AsyncSession, order: Order, invoice: InvoiceRead, now: datetime | None = None) -> InvoiceRead:
    """Give the invoice its number in order, or make it a simple bill for a store without GST."""
    if not flags.enabled(flags.PlatformFlag.GST_INVOICES):
        return invoice
    # Each line remembers whether the store charged GST when it was bought (also at 0%).
    charged = bool(invoice.totals.tax_amount) or any(item.tax_source != TaxSource.DISABLED for item in order.items)
    if not invoice.seller.gstin or not charged:
        invoice.is_tax_invoice = bool(invoice.totals.tax_amount)
        return invoice
    row = await session.scalar(select(OrderInvoice).where(OrderInvoice.order_id == order.id))
    if row is None:
        async with _own(session) as own:
            row = await _number(own, order, now or datetime.now(timezone.utc))
    if row is not None:
        invoice.invoice_number, invoice.invoice_date = row.label, row.issued_on
    return invoice


def _own(session: AsyncSession):
    """Its own connection: numbering commits, and must not commit the caller's work."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    return async_sessionmaker(bind=session.bind, expire_on_commit=False)() if session.bind is not None else AsyncSessionLocal()


async def number_dispatched(session: AsyncSession, now: datetime | None = None, limit: int = 500) -> int:
    """Number the invoices of packed orders, oldest first, so none is missed. The scheduler runs this. Commits."""
    from app.subscriptions.entitlements import gst_allowed

    now = now or datetime.now(timezone.utc)
    if not flags.enabled(flags.PlatformFlag.GST_INVOICES):
        return 0
    stores = await session.scalars(
        select(GstSettings.tenant_id).join(Tenant, Tenant.id == GstSettings.tenant_id).where(GstSettings.gst_enabled, GstSettings.gstin.is_not(None))
    )
    given = 0
    for tenant_id in stores.all():
        if not await gst_allowed(session, tenant_id):
            continue
        gst = await session.scalar(select(GstSettings).where(GstSettings.tenant_id == tenant_id))
        if gst.invoices_numbered_from is None:  # numbering starts now: orders placed before it keep their old number
            gst.invoices_numbered_from = now
            await session.commit()
            continue
        orders = await session.scalars(
            select(Order)
            .where(Order.tenant_id == tenant_id, Order.status.in_(DISPATCHED), Order.seller_gstin.is_not(None),
                   exists().where(OrderItem.order_id == Order.id, OrderItem.tax_source.is_distinct_from(TaxSource.DISABLED)),
                   Order.created_at >= gst.invoices_numbered_from, ~exists().where(OrderInvoice.order_id == Order.id))
            .order_by(Order.created_at).limit(limit)
        )  # fmt: skip
        for order in orders.all():
            given += await _number(session, order, now) is not None
    return given
