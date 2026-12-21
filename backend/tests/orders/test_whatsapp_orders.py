"""WhatsApp order requests: saved at checkout, confirmed by the store once paid, then one real order."""

from __future__ import annotations

import io
from decimal import Decimal
from uuid import UUID

import pytest
from PIL import Image
from sqlalchemy import func, select

from app.catalogue.models import InventoryItem
from app.cms.models import SiteSettings
from app.orders.models import Order
from app.payments.models import Payment
from app.subscriptions.constants import SubscriptionStatus
from app.subscriptions.service import SubscriptionService
from app.users.models import User
from app.whatsapp_orders.models import WhatsAppOrderRequest
from tests.orders.conftest import CART, CHECKOUT, address_payload

ADMIN = "/api/v1/admin/whatsapp-orders"
CONTACT = {"name": "Riya Shopper", "phone": "9833330077", "email": "riya@example.com"}


@pytest.fixture
async def store_whatsapp(session, tenant):
    session.add(SiteSettings(tenant_id=tenant.id, whatsapp_number="9846012345"))
    await session.commit()


async def _cart(client, variant_id, quantity=1) -> dict[str, str]:
    cart = (await client.post(f"{CART}/guest")).json()["data"]
    headers = {"X-Cart-Token": cart["guest_token"]}
    added = await client.post(f"{CART}/items", json={"variant_id": variant_id, "quantity": quantity}, headers=headers)
    assert added.status_code == 201, added.text
    return headers


async def _send(client, headers, key="checkout-key-0001", **overrides):
    body = {"contact": CONTACT, "address": address_payload(), **overrides}
    return await client.post(f"{CHECKOUT}/whatsapp-request", json=body, headers={**headers, "Idempotency-Key": key})


def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 60), (30, 160, 90)).save(out, format="PNG")
    return out.getvalue()


async def _stock(session, variant_id) -> tuple[int, int]:
    item = await session.scalar(select(InventoryItem).where(InventoryItem.variant_id == UUID(variant_id)))
    await session.refresh(item)
    return item.available_quantity, item.reserved_quantity


async def test_sending_saves_one_request_with_a_wa_number_and_touches_no_stock_or_sales(client, session, tenant, variant, store_whatsapp):
    headers = await _cart(client, variant["id"], 2)

    first = await _send(client, headers)
    again = await _send(client, headers)  # a double click
    fresh_key = await _send(client, headers, key="checkout-key-0002")  # same cart from a reloaded page

    assert first.status_code == 201, first.text
    data = first.json()["data"]
    assert data["request_number"].startswith("WA-") and data["status"] == "PENDING"
    assert Decimal(data["total_amount"]) >= Decimal("1998.00")
    assert data["request_number"] in data["message"] and "Riya Shopper" in data["message"] and "Quantity: 2" in data["message"]
    assert data["whatsapp_url"].startswith("https://wa.me/919846012345?text=")
    assert again.json()["data"]["request_number"] == data["request_number"]
    assert fresh_key.json()["data"]["request_number"] == data["request_number"]
    assert await session.scalar(select(func.count()).select_from(WhatsAppOrderRequest)) == 1
    assert await session.scalar(select(func.count()).select_from(Order)) == 0  # not a sale
    assert await _stock(session, variant["id"]) == (10, 0)  # nothing held


async def test_a_store_without_the_feature_or_a_number_cannot_take_requests(client, session, tenant, variant, store_whatsapp):
    await SubscriptionService(session, tenant.id).change_plan("BASIC", SubscriptionStatus.ACTIVE)
    headers = await _cart(client, variant["id"])
    refused = await _send(client, headers)
    assert refused.status_code == 403


async def test_the_store_finds_confirms_and_gets_exactly_one_order(client, session, tenant, variant, store_whatsapp, admin_headers):
    headers = await _cart(client, variant["id"], 2)
    sent = (await _send(client, headers)).json()["data"]
    number = sent["request_number"]
    total = sent["total_amount"]

    found = await client.get(f"{ADMIN}/{number.lower().replace('-', '')}", headers=admin_headers)
    listed = await client.get(ADMIN, params={"q": "98333 30077"}, headers=admin_headers)
    upload = await client.post(f"{ADMIN}/{number}/proof", files={"file": ("pay.png", _png(), "image/png")}, headers=admin_headers)
    proof = await client.get(f"{ADMIN}/{number}/proof", headers=admin_headers)
    not_checked = await client.post(f"{ADMIN}/{number}/confirm", json={"transaction_reference": "UTR123456", "received_amount": total}, headers=admin_headers)
    short = await client.post(f"{ADMIN}/{number}/confirm", json={"transaction_reference": "UTR123456", "received_amount": "1.00", "payment_verified": True}, headers=admin_headers)
    confirmed = await client.post(f"{ADMIN}/{number}/confirm", json={"transaction_reference": "UTR123456", "received_amount": total, "payment_verified": True}, headers=admin_headers)
    twice = await client.post(f"{ADMIN}/{number}/confirm", json={"transaction_reference": "UTR123456", "received_amount": total, "payment_verified": True}, headers=admin_headers)

    assert found.status_code == 200 and found.json()["data"]["customer_name"] == "Riya Shopper"
    assert found.json()["data"]["items"][0]["quantity"] == 2
    assert [r["request_number"] for r in listed.json()["data"]] == [number]
    assert upload.status_code == 200 and upload.json()["data"]["has_proof"] is True
    assert proof.status_code == 200 and proof.headers["content-type"] == "image/png" and "no-store" in proof.headers["cache-control"]
    assert not_checked.status_code == 400  # a screenshot alone is not proof
    assert short.status_code == 400
    assert confirmed.status_code == 200, confirmed.text
    body = confirmed.json()["data"]
    assert body["status"] == "CONFIRMED" and body["order_number"].startswith("ORD-")
    assert twice.json()["data"]["order_id"] == body["order_id"]

    orders = (await session.scalars(select(Order).where(Order.tenant_id == tenant.id))).all()
    assert len(orders) == 1
    order = orders[0]
    assert (order.status, order.payment_status, order.payment_method) == ("CONFIRMED", "PAID", "WHATSAPP")
    assert order.total_amount == Decimal(total) and order.delivery_city == "Bengaluru"
    payments = (await session.scalars(select(Payment).where(Payment.order_id == order.id))).all()
    assert [(p.provider, p.status, p.remittance_reference) for p in payments] == [("PREPAID", "PAID", "UTR123456")]
    assert await _stock(session, variant["id"]) == (10, 2)  # held for this order once, like any order
    from datetime import date

    today = date.today().isoformat()
    report = (await client.get("/api/v1/admin/reports/sales", params={"start_date": today, "end_date": today}, headers=admin_headers)).json()["data"]
    assert report["summary"]["orders"] == 1 and Decimal(report["summary"]["revenue"]) == Decimal(total)
    customers = (await session.scalars(select(User).where(User.phone == "+919833330077"))).all()
    assert len(customers) == 1 and order.customer_id == customers[0].id

    # The order then ships like any other paid order (no Razorpay needed).
    shipped = None
    for status in ("PROCESSING", "SHIPPED"):
        shipped = await client.patch(f"/api/v1/admin/orders/{order.id}/status", json={"status": status}, headers=admin_headers)
        assert shipped.status_code == 200, shipped.text
    assert await _stock(session, variant["id"]) == (8, 0)


async def test_a_second_request_by_the_same_phone_reuses_the_customer(client, session, tenant, variant, store_whatsapp, admin_headers):
    for key in ("key-aaaa-0001", "key-bbbb-0002"):
        headers = await _cart(client, variant["id"], 1)
        sent = (await _send(client, headers, key=key)).json()["data"]
        ok = await client.post(f"{ADMIN}/{sent['request_number']}/confirm", json={"transaction_reference": f"UTR-{key}", "received_amount": sent["total_amount"], "payment_verified": True}, headers=admin_headers)
        assert ok.status_code == 200, ok.text
    assert await session.scalar(select(func.count()).select_from(User).where(User.phone == "+919833330077")) == 1
    assert await session.scalar(select(func.count()).select_from(Order).where(Order.tenant_id == tenant.id)) == 2


async def test_no_overselling_when_stock_ran_out_before_confirming(client, session, tenant, new_variant, store_whatsapp, admin_headers):
    scarce = await new_variant(initial_quantity=1)
    a = (await _send(client, await _cart(client, scarce["id"]), key="key-scarce-001")).json()["data"]
    b = (await _send(client, await _cart(client, scarce["id"]), key="key-scarce-002")).json()["data"]
    body = lambda r: {"transaction_reference": "UTR998877", "received_amount": r["total_amount"], "payment_verified": True}  # noqa: E731

    first = await client.post(f"{ADMIN}/{a['request_number']}/confirm", json=body(a), headers=admin_headers)
    second = await client.post(f"{ADMIN}/{b['request_number']}/confirm", json=body(b), headers=admin_headers)

    assert first.status_code == 200
    assert second.status_code == 409 and "stock" in second.text.lower()
    still = (await client.get(f"{ADMIN}/{b['request_number']}", headers=admin_headers)).json()["data"]
    assert still["status"] == "PENDING" and still["order_id"] is None
    assert await session.scalar(select(func.count()).select_from(Order).where(Order.tenant_id == tenant.id)) == 1


async def test_cancel_and_expiry(client, session, tenant, variant, store_whatsapp, admin_headers):
    a = (await _send(client, await _cart(client, variant["id"]), key="key-cancel-001")).json()["data"]
    b = (await _send(client, await _cart(client, variant["id"]), key="key-expire-001")).json()["data"]
    cancelled = await client.post(f"{ADMIN}/{a['request_number']}/cancel", json={"reason": "Customer stopped replying"}, headers=admin_headers)
    late = await client.post(f"{ADMIN}/{a['request_number']}/confirm", json={"transaction_reference": "UTR111111", "received_amount": a["total_amount"], "payment_verified": True}, headers=admin_headers)
    req = await session.scalar(select(WhatsAppOrderRequest).where(WhatsAppOrderRequest.request_number == b["request_number"]))
    from datetime import datetime, timedelta, timezone

    req.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    await session.commit()
    expired = (await client.get(ADMIN, params={"status": "EXPIRED"}, headers=admin_headers)).json()["data"]

    assert cancelled.json()["data"]["status"] == "CANCELLED"
    assert late.status_code == 409
    assert [r["request_number"] for r in expired] == [b["request_number"]]
    assert await session.scalar(select(func.count()).select_from(Order)) == 0
    # Waiting and cancelled requests are not sales.
    from datetime import date

    today = date.today().isoformat()
    report = (await client.get("/api/v1/admin/reports/sales", params={"start_date": today, "end_date": today}, headers=admin_headers)).json()["data"]
    assert report["summary"]["orders"] == 0


async def test_another_store_cannot_see_or_confirm_a_request(client, session, tenant, variant, store_whatsapp, other_admin_headers):
    sent = (await _send(client, await _cart(client, variant["id"]))).json()["data"]
    other_admin = other_admin_headers
    seen = await client.get(f"{ADMIN}/{sent['request_number']}", headers=other_admin)
    proof = await client.get(f"{ADMIN}/{sent['request_number']}/proof", headers=other_admin)
    confirm = await client.post(f"{ADMIN}/{sent['request_number']}/confirm", json={"transaction_reference": "UTR222222", "received_amount": sent["total_amount"], "payment_verified": True}, headers=other_admin)
    assert seen.status_code in (401, 403, 404) and proof.status_code in (401, 403, 404) and confirm.status_code in (401, 403, 404)
    assert await session.scalar(select(func.count()).select_from(Order)) == 0


async def test_ordering_on_whatsapp_is_hidden_for_every_store_while_its_switch_is_off(
    client, session, tenant, variant, store_whatsapp, admin_headers, monkeypatch
):
    # 2026-12-21: hidden for every client for now (FEATURE_WHATSAPP_ORDERS, off by default).
    from app.core import flags
    from app.core.config import Settings, get_settings
    from app.subscriptions.entitlements import plan_features
    from app.subscriptions.models import SubscriptionPlan

    monkeypatch.setattr(get_settings(), "feature_whatsapp_orders", False)
    headers = await _cart(client, variant["id"])

    refused = await _send(client, headers)
    listed = await client.get(ADMIN, headers=admin_headers)
    pro_like = SubscriptionPlan(features={"whatsapp_order_button": True, "whatsapp_order_requests": True, "coupons": True})

    assert Settings.model_fields["feature_whatsapp_orders"].default is False
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "FEATURE_DISABLED"
    assert listed.status_code == 403
    assert plan_features(pro_like, {"whatsapp_order_button": True}) == frozenset({"coupons"})
    assert flags.all_flags()["whatsapp_orders"] is False
    assert await session.scalar(select(func.count()).select_from(WhatsAppOrderRequest)) == 0
