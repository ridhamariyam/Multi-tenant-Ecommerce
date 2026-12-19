"""Ecommee -> client emails about sales, and EMAIL_AUDIENCE=clients holding shopper mail back."""

from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from sqlalchemy import select

from app.core.config import get_settings
from app.notifications import email
from app.notifications.client_notices import queue_account_notices, queue_new_order_alerts
from app.notifications.models import EmailStatus, OutboxEmail
from app.orders.models import Order
from app.subscriptions.order_limit import month_start
from tests.orders.test_order_emails import smtp  # noqa: F401 - fixture
from tests.orders.test_order_sheets import _guest_order


async def _owned(session, tenant, address="owner@shop.example.com"):
    tenant.contact_email = address
    await session.commit()


async def _kinds(session, kind):
    return (await session.scalars(select(OutboxEmail).where(OutboxEmail.kind == kind))).all()


async def test_the_owner_gets_one_email_per_new_order(client, session, tenant, variant):
    await _owned(session, tenant)
    placed = await _guest_order(client, variant["id"], 2)

    assert await queue_new_order_alerts(session) == 1
    assert await queue_new_order_alerts(session) == 0  # never twice
    (row,) = await _kinds(session, "new-order")
    assert row.to_address == "owner@shop.example.com"
    assert placed["order_number"] in row.subject
    assert "Cash on delivery" in row.text_body


async def test_an_unpaid_online_order_is_not_announced(client, session, tenant, variant):
    await _owned(session, tenant)
    placed = await _guest_order(client, variant["id"])
    order = await session.get(Order, UUID(placed["id"]))
    order.payment_method, order.payment_status = "UPI", "PENDING"
    await session.commit()

    assert await queue_new_order_alerts(session) == 0
    order.payment_status = "PAID"
    await session.commit()
    assert await queue_new_order_alerts(session) == 1
    (row,) = await _kinds(session, "new-order")
    assert "Paid online" in row.text_body


async def test_last_months_orders_are_summed_once_on_the_first(client, session, tenant, variant):
    await _owned(session, tenant)
    for _ in range(2):
        await _guest_order(client, variant["id"])
    next_month = month_start() + timedelta(days=40)
    first_of_next = month_start(next_month)

    assert await queue_account_notices(session, now=first_of_next + timedelta(hours=1)) >= 1
    assert await queue_account_notices(session, now=first_of_next + timedelta(hours=2)) == 0
    (row,) = await _kinds(session, "monthly-summary")
    assert "got 2 orders" in row.subject and tenant.name in row.subject


async def test_clients_only_holds_shopper_email_back(client, session, tenant, variant, smtp, monkeypatch):  # noqa: F811
    await _owned(session, tenant)
    await email.enqueue(session, kind="order-confirmation", dedupe_key="old-shopper-mail", to="shopper@example.com", subject="s", text="t")
    await session.commit()
    monkeypatch.setattr(get_settings(), "email_audience", "clients")

    assert not await email.enqueue(session, kind="cart-reminder", dedupe_key="c-1", to="shopper@example.com", subject="s", text="t")
    await _guest_order(client, variant["id"])
    await queue_new_order_alerts(session)
    result = await email.send_due(session)

    assert result["sent"] == 1
    (message,) = smtp
    assert message["To"] == "owner@shop.example.com"
    held = await session.scalar(select(OutboxEmail).where(OutboxEmail.dedupe_key == "old-shopper-mail"))
    assert held.status == EmailStatus.PENDING  # kept, not sent
    assert not await _kinds(session, "cart-reminder")
