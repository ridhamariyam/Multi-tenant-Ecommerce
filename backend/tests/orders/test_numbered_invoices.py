"""GST invoice numbers in order, and a simple bill for a store without GST."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select, update

from app.core.config import get_settings
from app.orders import invoices
from app.orders.models import Order, OrderInvoice
from app.pricing.models import GstSettings
from tests.orders.conftest import ORDERS
from tests.orders.test_invoice_pdf import _gst, _text


async def _start(session, ago=1):
    await session.execute(update(GstSettings).values(invoices_numbered_from=datetime.now(timezone.utc) - timedelta(days=ago)))
    await session.commit()


async def _read(client, headers, order):
    return (await client.get(f"{ORDERS}/{order['id']}/invoice", headers=headers)).json()["data"]


def test_the_financial_year_and_the_16_character_limit():
    assert [invoices.financial_year(d) for d in (date(2027, 3, 31), date(2027, 4, 1), date(2099, 12, 1))] == ["2627", "2728", "9900"]
    assert invoices.label("INV-", "2627", 7) == "INV-2627-00007"
    assert len(invoices.label("A-VERY-LONG-PREFIX/", "2627", 123456)) == 16


async def test_numbers_run_in_order_and_never_change(client, session, admin_headers, customer_auth, order_in):
    await _gst(client, admin_headers, gst_enabled=True)
    await _start(session)
    orders = [await order_in(customer_auth, state="Karnataka") for _ in range(3)]
    first = await _read(client, customer_auth, orders[2])  # opened first: it gets the first number
    second = await _read(client, customer_auth, orders[0])
    assert first["invoice_number"].endswith("-00001") and second["invoice_number"].endswith("-00002") and first["is_tax_invoice"]
    assert (await _read(client, customer_auth, orders[2]))["invoice_number"] == first["invoice_number"]
    pdf = _text(await client.get(f"{ORDERS}/{orders[2]['id']}/invoice/pdf", headers=customer_auth))
    assert first["invoice_number"] in pdf and "TAX INVOICE" in pdf and "29ABCDE1234F1Z5" in pdf


async def test_two_at_once_get_different_numbers(client, session, engine, admin_headers, customer_auth, order_in):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    await _gst(client, admin_headers, gst_enabled=True)
    await _start(session)
    ids = [UUID((await order_in(customer_auth, state="Karnataka"))["id"]) for _ in range(4)]
    make = async_sessionmaker(engine, expire_on_commit=False)

    async def one(order_id):
        async with make() as s:
            order = await s.scalar(select(Order).where(Order.id == order_id))
            return (await invoices._number(s, order, datetime.now(timezone.utc))).number

    assert sorted(await asyncio.gather(*(one(i) for i in [*ids, *ids]))) == [1, 1, 2, 2, 3, 3, 4, 4]


async def test_packed_orders_are_numbered_without_opening_them(client, session, admin_headers, customer_auth, order_in, set_status):
    await _gst(client, admin_headers, gst_enabled=True)
    assert await invoices.number_dispatched(session) == 0  # numbering starts now
    packed, waiting = [await order_in(customer_auth, state="Karnataka") for _ in range(2)]
    for status in ("CONFIRMED", "PROCESSING", "PACKED"):
        await set_status(packed["id"], status)
    assert await invoices.number_dispatched(session) == 1 and await invoices.number_dispatched(session) == 0
    assert (await session.scalars(select(OrderInvoice.order_id))).all() == [UUID(packed["id"])]
    assert waiting


async def test_older_orders_keep_the_number_they_had(client, session, admin_headers, customer_auth, order_in):
    await _gst(client, admin_headers, gst_enabled=True)
    order = await order_in(customer_auth, state="Karnataka")
    await _start(session, ago=-1)
    assert (await _read(client, customer_auth, order))["invoice_number"] == f"INV-{order['order_number']}"


async def test_a_store_that_does_not_charge_gst_gives_a_simple_bill(client, session, admin_headers, customer_auth, order_in):
    await _gst(client, admin_headers, gst_enabled=False)
    order = await order_in(customer_auth)
    seen = await _read(client, customer_auth, order)
    assert seen["is_tax_invoice"] is False and float(seen["totals"]["tax_amount"]) == 0
    pdf = _text(await client.get(f"{ORDERS}/{order['id']}/invoice/pdf", headers=customer_auth))
    assert "BILL" in pdf and order["order_number"] in pdf
    assert not any(word in pdf for word in ("TAX INVOICE", "HSN", "CGST", "IGST", "GSTIN", "Taxable"))
    assert (await session.scalars(select(OrderInvoice.id))).all() == []


async def test_nothing_changes_with_the_switch_off(client, session, admin_headers, customer_auth, order_in, monkeypatch):
    monkeypatch.setattr(get_settings(), "feature_gst_invoices", False)
    await _gst(client, admin_headers, gst_enabled=True)
    order = await order_in(customer_auth, state="Karnataka")
    assert (await _read(client, customer_auth, order))["invoice_number"] == f"INV-{order['order_number']}"
    assert await invoices.number_dispatched(session) == 0
