"""The figures the assistant may use, all counted from one store's own data.

Totals and product names only: never a shopper's name, phone, email or address.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalogue.models import Product
from app.integrations.order_sheets import is_sale
from app.lifecycle.service import IST
from app.orders.models import Order, OrderItem
from app.whatsapp.summary import low_stock


def _periods(today: date) -> dict[str, tuple[date, date]]:
    month = today.replace(day=1)
    last_end = month - timedelta(days=1)
    return {
        "today": (today, today),
        "yesterday": (today - timedelta(days=1), today - timedelta(days=1)),
        "last 7 days": (today - timedelta(days=6), today),
        "this month": (month, today),
        "last month": (last_end.replace(day=1), last_end),
        "last 12 months": (today - timedelta(days=364), today),
    }


def _money(value: Decimal | int) -> float | int:
    value = round(Decimal(value), 2)
    return int(value) if value == value.to_integral_value() else float(value)


async def collect(session: AsyncSession, tenant_id: uuid.UUID, currency: str, now: datetime) -> dict:
    today = now.astimezone(IST).date()
    periods = _periods(today)
    since = datetime.combine(min(a for a, _ in periods.values()), time.min, IST)
    day = func.date(func.timezone("Asia/Kolkata", Order.created_at))
    mine = (Order.tenant_id == tenant_id, Order.created_at >= since, Order.created_at <= now)
    daily = (await session.execute(select(day, func.count(Order.id), func.sum(Order.total_amount)).where(*mine, is_sale()).group_by(day))).all()

    out: dict = {"date": f"{today.day} {today:%B %Y}", "currency": currency, "periods": {}}
    for name, (start, end) in periods.items():
        rows = [(n, amount) for d, n, amount in daily if start <= d <= end]
        orders, sales = sum(n for n, _ in rows), sum((a for _, a in rows), Decimal(0))
        out["periods"][name] = {
            "orders": orders, "sales": _money(sales), "average_order": _money(sales / orders) if orders else 0,
            "from": f"{start.day} {start:%B %Y}", "to": f"{end.day} {end:%B %Y}",
        }  # fmt: skip
    for name in ("last 7 days", "this month", "last month"):
        start, end = periods[name]
        sold = func.sum(OrderItem.quantity)
        best = await session.execute(
            select(OrderItem.product_name, sold)
            .join(Order, (Order.id == OrderItem.order_id) & (Order.tenant_id == OrderItem.tenant_id))
            .where(Order.tenant_id == tenant_id, is_sale(), Order.created_at >= datetime.combine(start, time.min, IST),
                   Order.created_at < datetime.combine(end + timedelta(days=1), time.min, IST), Order.created_at <= now)
            .group_by(OrderItem.product_name).order_by(sold.desc(), OrderItem.product_name).limit(5)
        )  # fmt: skip
        out["periods"][name]["best_sellers"] = [{"product": p, "sold": int(n)} for p, n in best.all()]

    statuses = await session.execute(select(Order.status, func.count(Order.id)).where(Order.tenant_id == tenant_id).group_by(Order.status))
    out["orders_by_status_now"] = {s.lower().replace("_", " "): int(n) for s, n in statuses.all()}
    waiting = select(func.count(Order.id)).where(Order.tenant_id == tenant_id, Order.cod_confirmation == "NOT_CONFIRMED", Order.status == "PENDING")
    out["cash_orders_not_confirmed"] = int(await session.scalar(waiting) or 0)
    low = (await session.execute(low_stock(tenant_id))).all()
    out["low_stock"] = {"products": len(low), "list": [{"product": n, "left": max(int(left), 0)} for n, left in low[:20]]}
    on_sale = select(func.count(Product.id)).where(Product.tenant_id == tenant_id, Product.status == "ACTIVE")
    out["products_on_sale"] = int(await session.scalar(on_sale) or 0)
    return out
