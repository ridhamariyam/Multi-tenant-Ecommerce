"""WhatsApp messages: what is sent, what it costs, cash-order confirmation, carts, campaigns, wallet."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import func, select, update

from app.cart.models import Cart
from app.core.config import get_settings
from app.notifications.models import OutboxEmail
from app.orders.models import Order
from app.stores.models import Store
from app.whatsapp import campaigns, events, provider, service
from app.whatsapp import models as m
from app.whatsapp import templates as t
from tests.orders.conftest import CART, CHECKOUT, address_payload

WA = "/api/v1/brand/whatsapp"
SHOP = "/api/v1/storefront/whatsapp"
HOOK = "/api/v1/whatsapp"
PHONE = "+919833330001"


def noon() -> datetime:
    """Midday in India today, or yesterday if that is still to come: offers may go, and every order is "recent"."""
    now = datetime.now(timezone.utc)
    return now.replace(hour=6, minute=30, second=0, microsecond=0) + timedelta(days=1)


@pytest_asyncio.fixture(loop_scope="session")
async def shop(session, tenant):
    session.add(Store(tenant_id=tenant.id, name="Asha Silks", subdomain="asha-silks", published=True, published_at=datetime.now(timezone.utc)))
    row = await service.settings_row(session, tenant.id)
    long_ago = datetime.now(timezone.utc) - timedelta(hours=1)
    row.order_updates, row.order_updates_since, row.cod_confirmation_since = True, long_ago, long_ago
    await session.commit()
    session.expunge(tenant)  # its id stays readable after a rollback
    return tenant


async def _set(session, tenant, **values):
    await session.execute(update(m.WhatsAppSettings).where(m.WhatsAppSettings.tenant_id == tenant.id).values(**values))
    await session.commit()


async def _all(session, *where):
    query = select(m.WhatsAppMessage).where(*where).order_by(m.WhatsAppMessage.created_at)
    return (await session.scalars(query.execution_options(populate_existing=True))).all()


async def _add(session, tenant, n=1, kind=m.ORDER, phone=PHONE, now=None):
    template = t.ORDER_DELIVERED if kind == m.ORDER else t.OFFER_MESSAGE
    for _ in range(n):
        assert await service.enqueue(session, tenant.id, template=template, kind=kind, to=phone, params=["Asha", "ORD-1", "Asha Silks"], key=uuid.uuid4().hex, now=now)
    await session.commit()


async def _balance(session, tenant):
    return (await service.settings_row(session, tenant.id)).balance


@pytest.fixture
def small(monkeypatch):
    """One message of each kind included, so the wallet is reached quickly."""
    monkeypatch.setattr(service, "INCLUDED", {m.OFFER: 1, m.ORDER: 1})


# ------------------------------------------------------------ order updates


async def test_an_order_is_messaged_once_when_confirmed_shipped_and_delivered(session, shop, customer_auth, order_in, set_status):
    order = await order_in(customer_auth)
    for _ in range(3):
        await events.queue_all(session)
    for status in ("CONFIRMED", "PROCESSING", "PACKED"):
        await set_status(order["id"], status)
    await set_status(order["id"], "SHIPPED", courier_name="DTDC", tracking_number="D123")
    await events.queue_all(session)
    for status in ("OUT_FOR_DELIVERY", "DELIVERED"):
        await set_status(order["id"], status)
    for _ in range(2):
        await events.queue_all(session)
    rows = await _all(session)
    assert [r.template for r in rows] == [t.ORDER_CONFIRMED, t.ORDER_SHIPPED, t.ORDER_DELIVERED]
    assert rows[1].params[3] == "Courier: DTDC, tracking number D123." and order["order_number"] in rows[0].params
    assert all("asha-silks" in r.link_url for r in rows)
    assert (await service.send_due(session))["sent"] == 3 and (await service.send_due(session))["sent"] == 0
    assert {r.charge for r in await _all(session)} == {m.ALLOWANCE}


async def test_orders_from_before_it_was_switched_on_are_left_alone(session, shop, customer_auth, order_in):
    await order_in(customer_auth)
    await _set(session, shop, order_updates_since=datetime.now(timezone.utc))
    await events.queue_all(session)
    assert await _all(session) == []


async def test_nothing_happens_with_the_switch_off(client, session, shop, customer_auth, order_in, monkeypatch):
    await order_in(customer_auth)
    monkeypatch.setattr(get_settings(), "feature_whatsapp_api", False)
    assert await events.queue_all(session) == {"queued": 0, "not_confirmed": 0, "failed": 0}
    assert (await client.get(f"{HOOK}/links/abc")).status_code in (403, 404)
    assert await _all(session) == []


# ------------------------------------------------------------ what it costs


async def test_included_messages_go_first_then_the_wallet_then_it_stops(session, shop, small):
    await service.top_up(session, shop.id, 40, "t1")
    await _add(session, shop, 4)
    out = await service.send_due(session)
    assert (out["sent"], out["skipped"]) == (3, 1)  # one included, two at 20 paise, nothing left
    assert await _balance(session, shop) == 0
    rows = await _all(session)
    assert sorted((r.charge or "-", r.price) for r in rows) == [("-", 0), ("allowance", 0), ("wallet", 20), ("wallet", 20)]
    assert [r.reason for r in rows if r.status == m.SKIPPED] == [service.EMPTY]


async def test_an_offer_costs_120_paise(session, shop, small):
    await service.agree(session, shop.id, PHONE, "Asha", "checkout")
    await service.top_up(session, shop.id, 20000, "t1")
    await _add(session, shop, 2, m.OFFER, now=noon())
    assert (await service.send_due(session, now=noon()))["sent"] == 2
    assert await _balance(session, shop) == 20000 - 120


async def test_a_refused_message_is_given_back_once_and_never_charged_twice(session, shop, small, monkeypatch):
    await service.top_up(session, shop.id, 100, "t1")
    await _add(session, shop, 1)
    await service.send_due(session)  # uses the included one
    await _add(session, shop, 1)
    tries = []

    async def busy(*args):
        tries.append(1)
        raise provider.NotSent("busy", retry=True)

    good = provider.send
    monkeypatch.setattr(provider, "send", busy)
    now = datetime.now(timezone.utc)
    await service.send_due(session, now=now)
    assert await _balance(session, shop) == 100
    await service.send_due(session, now=now)  # not before its next try
    assert len(tries) == 1
    monkeypatch.setattr(provider, "send", good)
    await service.send_due(session, now=now + timedelta(minutes=5))
    assert await _balance(session, shop) == 80
    entries = (await session.scalars(select(m.WhatsAppWalletEntry.amount).order_by(m.WhatsAppWalletEntry.created_at))).all()
    assert sorted(entries) == [-20, -20, 20, 100]


async def test_no_clear_answer_is_never_sent_again(session, shop, monkeypatch):
    calls = []

    async def lost(*args):
        calls.append(1)
        raise provider.Unknown("ReadTimeout")

    monkeypatch.setattr(provider, "send", lost)
    await _add(session, shop, 1)
    for minutes in (0, 5, 60):
        await service.send_due(session, now=datetime.now(timezone.utc) + timedelta(minutes=minutes))
    row = (await _all(session))[0]
    assert len(calls) == 1 and row.status == m.SENT and "No clear answer" in row.reason


async def test_a_restart_halfway_does_not_send_twice(session, shop):
    await _add(session, shop, 1)
    await session.execute(update(m.WhatsAppMessage).values(status=m.SENDING, started_at=datetime.now(timezone.utc) - timedelta(minutes=20)))
    await session.commit()
    assert (await service.send_due(session))["sent"] == 0
    assert (await _all(session))[0].status == m.SENT


async def test_the_daily_limit_holds_the_rest_until_tomorrow(session, shop):
    await _set(session, shop, daily_limit=2)
    await _add(session, shop, 3)
    now = datetime.now(timezone.utc)
    assert (await service.send_due(session, now=now)) == {"sent": 2, "failed": 0, "skipped": 0, "later": 1}
    waiting = await _all(session, m.WhatsAppMessage.status == m.PENDING)
    assert len(waiting) == 1 and waiting[0].send_after > now


async def test_the_owner_is_told_once_that_the_balance_is_low(session, shop, small, make_user, monkeypatch):
    told = []

    async def notice(session, tenant_id, balance, key):
        told.append(balance)

    monkeypatch.setattr("app.notifications.client_notices.whatsapp_balance_low", notice)
    await service.top_up(session, shop.id, 100, "t1")
    await _add(session, shop, 4)
    await service.send_due(session)
    assert told == [80]
    await service.top_up(session, shop.id, 20000, "t2")
    assert not (await service.stats(session, shop.id))["running_low"]


async def test_a_delivery_report_can_come_many_times(client, session, shop, small, monkeypatch):
    monkeypatch.setattr(get_settings(), "msg91_webhook_key", "hook-key")
    await service.top_up(session, shop.id, 100, "t1")
    await _add(session, shop, 2)
    await service.send_due(session)
    paid = next(r for r in await _all(session) if r.charge == m.WALLET)
    report = {"requestId": paid.provider_id, "customerNumber": PHONE[1:], "eventName": "failed", "reason": "Not on WhatsApp", "direction": 1, "uuid": "wamid.1"}
    assert (await client.post(f"{HOOK}/webhook", json=report)).status_code == 401
    assert (await client.post(f"{HOOK}/webhook", json=report, headers={"x-ecommee-key": "wrong"})).status_code == 401
    for _ in range(3):
        r = await client.post(f"{HOOK}/webhook", json=report, headers={"x-ecommee-key": "hook-key"})
        assert r.status_code == 200, r.text
    assert await _balance(session, shop) == 100
    after = await _all(session, m.WhatsAppMessage.id == paid.id)
    assert (after[0].status, after[0].reason) == (m.FAILED, "Not on WhatsApp")


async def test_a_late_failed_report_does_not_undo_a_delivery(session, shop):
    await _add(session, shop, 1)
    await service.send_due(session)
    row = (await _all(session))[0]
    base = {"requestId": row.provider_id, "customerNumber": PHONE[1:], "direction": 1}
    for event in ("delivered", "sent", "failed"):
        await service.handle_report(session, {**base, "eventName": event})
    row = (await _all(session))[0]
    assert row.status == m.DELIVERED and row.refunded_at is None


# ------------------------------------------------------------ cash on delivery


async def test_a_shopper_confirms_a_cash_order(client, session, shop, customer_auth, order_in):
    await _set(session, shop, cod_confirmation=True)
    placed = await order_in(customer_auth)
    await events.queue_all(session)
    rows = await _all(session)
    assert [r.template for r in rows] == [t.COD_CONFIRM]  # not a second "confirmed" message
    token = rows[0].link_url.split("t=")[1]
    seen = (await client.post(f"{SHOP}/cod/view", json={"token": token})).json()["data"]
    assert seen["state"] == "open" and seen["order_number"] == placed["order_number"] and set(seen) == {"order_number", "total", "state"}
    order = await session.get(Order, uuid.UUID(placed["id"]), populate_existing=True)
    assert order.cod_confirmation == events.WAITING  # looking doesn't confirm
    for _ in range(2):
        assert (await client.post(f"{SHOP}/cod/confirm", json={"token": token})).json()["data"]["state"] == "confirmed"
    order = await session.get(Order, uuid.UUID(placed["id"]), populate_existing=True)
    assert (order.cod_confirmation, order.status) == (events.CONFIRMED, "PENDING")
    bad = token[:-1] + ("0" if token[-1] != "0" else "1")
    assert (await client.post(f"{SHOP}/cod/confirm", json={"token": bad})).status_code == 404


async def test_the_link_works_only_on_its_own_store(client, other_client, other_tenant, session, shop, customer_auth, order_in):
    placed = await order_in(customer_auth)
    r = await other_client.post(f"{SHOP}/cod/view", json={"token": events.cod_token(uuid.UUID(placed["id"]))})
    assert r.status_code == 404


async def test_no_reply_in_24_hours_is_not_confirmed_and_nothing_is_cancelled(client, session, shop, customer_auth, order_in):
    await _set(session, shop, cod_confirmation=True)
    placed = await order_in(customer_auth)
    order_id, now = uuid.UUID(placed["id"]), datetime.now(timezone.utc)
    await events.queue_all(session)
    await events.queue_all(session, now=now + timedelta(hours=30))  # never sent: the shopper has not been asked yet
    assert (await session.get(Order, order_id, populate_existing=True)).cod_confirmation == events.WAITING
    await service.send_due(session)
    await events.queue_all(session, now=now + timedelta(hours=23))
    assert (await session.get(Order, order_id, populate_existing=True)).cod_confirmation == events.WAITING
    assert (await events.queue_all(session, now=now + timedelta(hours=25)))["not_confirmed"] == 1
    order = await session.get(Order, order_id, populate_existing=True)
    assert (order.cod_confirmation, order.status) == (events.NOT_CONFIRMED, "PENDING")
    # A late yes still counts.
    assert (await client.post(f"{SHOP}/cod/confirm", json={"token": events.cod_token(order_id)})).json()["data"]["state"] == "confirmed"


async def test_a_shopper_who_could_not_be_asked_is_not_blamed(session, shop, customer_auth, order_in):
    await _set(session, shop, cod_confirmation=True)
    placed = await order_in(customer_auth)
    await events.queue_all(session)
    await session.execute(update(m.WhatsAppMessage).values(status=m.FAILED))
    await session.commit()
    await events.queue_all(session)
    assert (await session.get(Order, uuid.UUID(placed["id"]), populate_existing=True)).cod_confirmation is None


# ------------------------------------------------------------ offers only with a yes


async def _guest(client, variant, opt_in, checkout=False, phone="9833330001"):
    cart = (await client.post(f"{CART}/guest")).json()["data"]
    headers = {"X-Cart-Token": cart["guest_token"]}
    assert (await client.post(f"{CART}/items", json={"variant_id": variant["id"], "quantity": 1}, headers=headers)).status_code == 201
    if checkout:
        contact = {"name": "Asha Guest", "phone": phone, "email": "asha@example.com", "whatsapp_opt_in": opt_in}
        r = await client.post(f"{CHECKOUT}/guest", json={"contact": contact, "address": address_payload()}, headers=headers)
        assert r.status_code == 201, r.text
    else:
        r = await client.put("/api/v1/storefront/cart/contact", json={"name": "Asha K", "phone": phone, "whatsapp_opt_in": opt_in}, headers=headers)
        assert r.status_code == 200, r.text


async def test_ticking_the_box_at_checkout_is_the_only_yes(client, session, shop, variant):
    await _guest(client, variant, False, checkout=True)
    assert not await service.agreed(session, shop.id, PHONE)
    await _guest(client, variant, True, checkout=True)
    assert await service.agreed(session, shop.id, PHONE)
    await _guest(client, variant, False, checkout=True)  # leaving it empty later is not a "stop"
    assert await service.agreed(session, shop.id, PHONE)


async def test_a_tick_can_be_taken_back_before_ordering(client, session, shop, variant):
    cart = (await client.post(f"{CART}/guest")).json()["data"]
    headers = {"X-Cart-Token": cart["guest_token"]}
    await client.post(f"{CART}/items", json={"variant_id": variant["id"], "quantity": 1}, headers=headers)

    async def typed(**box):
        r = await client.put("/api/v1/storefront/cart/contact", json={"name": "Asha", "phone": "9833330001", **box}, headers=headers)
        assert r.status_code == 200, r.text
        return await service.agreed(session, shop.id, PHONE)

    assert not await typed()  # the box wasn't touched
    assert await typed(whatsapp_opt_in=True)
    assert await typed()  # still typing: the yes stays
    assert not await typed(whatsapp_opt_in=False)
    await _guest(client, variant, True, checkout=True)
    assert await typed(whatsapp_opt_in=False)  # a yes given with an order ends with STOP, not with a later cart


async def test_a_signed_in_shopper_is_asked_too(client, session, shop, customer_auth, address, variant):
    async def order(**box):
        await client.post(f"{CART}/items", json={"variant_id": variant["id"], "quantity": 1}, headers=customer_auth)
        r = await client.post(CHECKOUT, json={"address_id": address["id"], **box}, headers=customer_auth)
        assert r.status_code == 201, r.text
        return await service.agreed(session, shop.id, address["phone"])

    assert not await order()
    assert await order(whatsapp_opt_in=True)


async def test_one_cart_reminder_only_to_those_who_agreed(client, session, shop, variant):
    await _set(session, shop, cart_reminders=True, order_updates=False)
    await _guest(client, variant, True)
    await _guest(client, variant, False, phone="9833330002")
    now = noon()
    await session.execute(update(Cart).values(last_activity_at=now - timedelta(hours=2)))
    await session.commit()
    for _ in range(3):
        await events.queue_all(session, now=now)
    rows = await _all(session)
    assert [(r.template, r.to_phone, r.kind) for r in rows] == [(t.CART_REMINDER, PHONE, m.OFFER)]
    assert rows[0].link_url.endswith("/cart")


async def test_a_shopper_who_ordered_gets_no_cart_reminder(client, session, shop, variant):
    await _set(session, shop, cart_reminders=True, order_updates=False)
    await _guest(client, variant, True)
    now = datetime.now(timezone.utc)
    await session.execute(update(Cart).values(last_activity_at=now - timedelta(hours=1, minutes=5)))
    await session.commit()
    await _guest(client, variant, True, checkout=True)
    await events.queue_all(session, now=now + timedelta(minutes=10))
    assert await _all(session) == []


async def test_offers_wait_for_the_morning_and_stop_means_stop(session, shop):
    await service.agree(session, shop.id, PHONE, "Asha", "checkout")
    late = noon() + timedelta(hours=11)  # 11 pm in India
    await _add(session, shop, 1, m.OFFER, now=late)
    assert (await service.send_due(session, now=late))["later"] == 1
    assert await service.handle_report(session, {"customerNumber": PHONE[1:], "direction": 0, "button": '{"payload":"Stop offers","text":"Stop offers"}'}) == "stopped"
    out = await service.send_due(session, now=late + timedelta(hours=11))
    assert out["skipped"] == 1 and (await _all(session))[0].reason == "Stopped offers"


async def test_stop_answers_only_the_store_that_was_replied_to(session, shop, other_tenant):
    for tenant in (shop, other_tenant):
        await service.agree(session, tenant.id, PHONE, "Asha", "checkout")
    await _add(session, shop, 1, m.OFFER)
    await session.execute(update(m.WhatsAppMessage).values(wa_id="wamid.X"))
    await session.commit()
    await service.handle_report(session, {"customerNumber": PHONE[1:], "direction": "0", "text": "STOP", "replyMsgId": "wamid.X"})
    assert not await service.agreed(session, shop.id, PHONE) and await service.agreed(session, other_tenant.id, PHONE)
    await service.handle_report(session, {"customerNumber": PHONE[1:], "direction": "0", "text": "stop"})
    assert not await service.agreed(session, other_tenant.id, PHONE)


# ------------------------------------------------------------ campaigns


async def test_a_campaign_shows_its_cost_and_sends_only_to_those_who_agreed(session, shop, small):
    for i in range(3):
        await service.agree(session, shop.id, f"+91983333000{i}", "Asha", "checkout")
    await service.stop(session, "+919833330002", shop.id)
    row = m.WhatsAppCampaign(tenant_id=shop.id, name="Onam", body="All sarees\nare 20% off.")
    session.add(row)
    await session.commit()
    campaign_id = row.id
    seen = await campaigns.cost(session, shop.id, "ALL")
    assert (seen["messages"], seen["included"], seen["charge"], seen["enough"]) == (2, 1, 120, False)
    with pytest.raises(Exception, match="Add money"):
        await campaigns.send(session, shop.id, campaign_id, 2)
    await session.rollback()
    await service.top_up(session, shop.id, 20000, "t1")
    await session.commit()
    with pytest.raises(Exception, match="now takes 2"):
        await campaigns.send(session, shop.id, campaign_id, 1)
    await session.rollback()
    await campaigns.send(session, shop.id, campaign_id, 2)
    with pytest.raises(Exception, match="already sent"):
        await campaigns.send(session, shop.id, campaign_id, 2)
    await session.rollback()
    assert (await service.send_due(session, now=noon()))["sent"] == 2
    rows = await _all(session)
    assert len(rows) == 2 and rows[0].params[2] == "All sarees are 20% off."
    assert (await campaigns.results(session, shop.id))[campaign_id] == {"sent": 2, "waiting": 0, "not_sent": 0}
    assert await _balance(session, shop) == 20000 - 120


async def test_a_campaign_can_be_stopped(session, shop):
    await service.agree(session, shop.id, PHONE, "Asha", "checkout")
    row = m.WhatsAppCampaign(tenant_id=shop.id, name="Onam", body="Sale")
    session.add(row)
    await session.commit()
    campaign_id = row.id
    await campaigns.send(session, shop.id, campaign_id, 1)
    await campaigns.stop(session, shop.id, campaign_id)
    assert (await service.send_due(session, now=noon()))["sent"] == 0


# ------------------------------------------------------------ MSG91


async def test_what_is_sent_to_msg91(monkeypatch):
    for key, value in {"msg91_whatsapp_number": "919000000000", "msg91_whatsapp_namespace": "ns"}.items():
        monkeypatch.setattr(get_settings(), key, value)
    sent = provider.body(t.ORDER_CONFIRMED, PHONE, ["Asha", "ORD-1", "Asha Silks", "₹10"], "abc")
    target = sent["payload"]["template"]["to_and_components"][0]
    assert target["to"] == [PHONE[1:]] and target["components"]["body_4"]["value"] == "₹10"
    assert target["components"]["button_1"]["value"] == "abc" and sent["payload"]["template"]["name"] == "ecommee_order_confirmed"


async def test_a_message_link_opens_its_page(client, session, shop):
    await service.enqueue(session, shop.id, template=t.ORDER_DELIVERED, kind=m.ORDER, to=PHONE, params=["a", "b", "c"], key="k", link="https://shop.example/x")
    await session.commit()
    code = (await _all(session))[0].link_code
    assert (await client.get(f"{HOOK}/links/{code}")).json()["data"] == {"url": "https://shop.example/x"}
    assert (await client.get(f"{HOOK}/links/nope")).status_code == 404


def test_the_templates_to_submit_match_the_code():
    page = Path(__file__).resolve().parents[3] / "docs" / "whatsapp-templates.md"
    if not page.exists():
        pytest.skip("docs are not in this copy")
    text = page.read_text()
    for template in t.TEMPLATES.values():
        assert template.name in text and template.text in text, template.name
        assert len(set(re.findall(r"\{\{(\d)\}\}", template.text))) == template.values
        for sample in template.samples:
            assert sample in text


async def test_low_balance_and_summary_emails_are_client_emails():
    from app.notifications.email import CLIENT_KINDS

    assert {"whatsapp-balance", "daily-summary"} <= CLIENT_KINDS


async def test_no_email_is_sent_by_whatsapp_order_messages(session, shop, customer_auth, order_in):
    before = await session.scalar(select(func.count(OutboxEmail.id)))
    await order_in(customer_auth)
    count = await session.scalar(select(func.count(OutboxEmail.id)))
    await events.queue_all(session)
    assert await session.scalar(select(func.count(OutboxEmail.id))) == count >= before
