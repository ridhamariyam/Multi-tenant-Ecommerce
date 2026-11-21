"""Buying prepaid packs on the platform's Razorpay account (Razorpay faked)."""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.notifications.models import OutboxEmail
from app.subscriptions import billing
from app.subscriptions.models import BillingWebhookEvent, CreditPack

KEY_SECRET = "platform-key-secret"
WEBHOOK_SECRET = "billing-webhook-secret"
PACKS = "/api/v1/brand/billing/packs"


@pytest.fixture
def razorpay(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_Platform1")
    monkeypatch.setattr(settings, "razorpay_key_secret", KEY_SECRET)
    monkeypatch.setattr(settings, "razorpay_billing_webhook_secret", WEBHOOK_SECRET)
    state = {"orders": {}, "payments": {}}

    async def fake_call(method, path, body=None):
        if method == "POST" and path == "/orders":
            order_id = f"order_{len(state['orders']) + 1}"
            state["orders"][order_id] = body
            return {"id": order_id, **body}
        if method == "GET" and path.startswith("/payments/"):
            return state["payments"][path.split("/")[2]]
        raise AssertionError(path)

    monkeypatch.setattr(billing, "_call", fake_call)
    return state


def _pay(state, order_id: str, payment_id: str, *, amount: int | None = None, currency="INR", status="captured") -> dict:
    order = state["orders"][order_id]
    payment = {
        "id": payment_id, "order_id": order_id, "amount": order["amount"] if amount is None else amount,
        "currency": currency, "status": status, "notes": order["notes"],
    }  # fmt: skip
    state["payments"][payment_id] = payment
    return payment


def _signed(order_id: str, payment_id: str) -> dict:
    sig = hmac.new(KEY_SECRET.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    return {"razorpay_order_id": order_id, "razorpay_payment_id": payment_id, "razorpay_signature": sig}


async def _webhook(platform, payment: dict, event_id: str):
    body = json.dumps({"event": "payment.captured", "created_at": 1795000000, "payload": {"payment": {"entity": payment}}}).encode()
    sig = hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return await platform.post(
        "/api/v1/billing/razorpay/webhook", content=body,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": event_id},
    )  # fmt: skip


async def _packs(session, brand_id):
    session.expire_all()
    return (await session.scalars(select(CreditPack).where(CreditPack.tenant_id == brand_id))).all()


async def test_buying_a_message_pack(platform, session, make_merchant, make_brand, razorpay):
    brand = await make_brand(await make_merchant("buyer@packs.example.com"), "Buyer", plan="GROWTH")

    started = (await platform.post(f"{PACKS}/MESSAGES_1000/checkout", headers=brand.headers)).json()["data"]
    _pay(razorpay, started["order_id"], "pay_1")
    confirmed = await platform.post(f"{PACKS}/confirm", json=_signed(started["order_id"], "pay_1"), headers=brand.headers)

    assert started["amount"] == 39900 and started["key_id"] == "rzp_test_Platform1"
    assert razorpay["orders"][started["order_id"]]["notes"]["tenant_id"] == str(brand.id)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["data"]["pack_credits"]["message"] == 1000
    packs = await _packs(session, brand.id)
    assert [(p.kind, p.credits_total, p.amount, p.payment_ref) for p in packs] == [("message", 1000, 39900, "pay_1")]
    receipt = await session.scalar(select(OutboxEmail).where(OutboxEmail.kind == "pack-receipt"))
    assert receipt is not None and "₹399.00" in receipt.text_body


async def test_a_forged_signature_adds_nothing(platform, session, make_merchant, make_brand, razorpay):
    brand = await make_brand(await make_merchant("forger@packs.example.com"), "Forger", plan="GROWTH")
    started = (await platform.post(f"{PACKS}/AI_IMAGES_50/checkout", headers=brand.headers)).json()["data"]
    _pay(razorpay, started["order_id"], "pay_x")

    forged = {**_signed(started["order_id"], "pay_x"), "razorpay_signature": "0" * 64}
    response = await platform.post(f"{PACKS}/confirm", json=forged, headers=brand.headers)

    assert response.status_code == 400 and response.json()["error"]["code"] == "PAYMENT_INVALID_SIGNATURE"
    assert await _packs(session, brand.id) == []


@pytest.mark.parametrize(("amount", "currency", "status"), [(100, "INR", "captured"), (99900, "USD", "captured"), (99900, "INR", "authorized")])
async def test_a_payment_that_does_not_match_the_pack_adds_nothing(platform, session, make_merchant, make_brand, razorpay, amount, currency, status):
    brand = await make_brand(await make_merchant(f"cheap-{amount}-{currency.lower()}-{status}@packs.example.com"), "Cheap", plan="GROWTH")
    started = (await platform.post(f"{PACKS}/AI_IMAGES_50/checkout", headers=brand.headers)).json()["data"]
    _pay(razorpay, started["order_id"], "pay_c", amount=amount, currency=currency, status=status)

    response = await platform.post(f"{PACKS}/confirm", json=_signed(started["order_id"], "pay_c"), headers=brand.headers)

    assert response.status_code == 400
    assert await _packs(session, brand.id) == []


async def test_webhook_retries_and_confirm_together_add_one_pack(platform, session, make_merchant, make_brand, razorpay):
    brand = await make_brand(await make_merchant("twice@packs.example.com"), "Twice", plan="PRO")
    started = (await platform.post(f"{PACKS}/MESSAGES_1000/checkout", headers=brand.headers)).json()["data"]
    payment = _pay(razorpay, started["order_id"], "pay_dup")

    first = await _webhook(platform, payment, "evt_1")
    retry = await _webhook(platform, payment, "evt_1")  # Razorpay retrying the same delivery
    second_event = await _webhook(platform, payment, "evt_2")  # a second event for the same payment
    confirm = await platform.post(f"{PACKS}/confirm", json=_signed(started["order_id"], "pay_dup"), headers=brand.headers)

    assert first.json()["data"]["result"] == "applied"
    assert retry.json()["data"]["result"] == "duplicate"
    assert second_event.json()["data"]["result"] == "ignored"
    assert confirm.status_code == 200
    assert len(await _packs(session, brand.id)) == 1
    receipts = await session.scalar(select(func.count()).select_from(OutboxEmail).where(OutboxEmail.kind == "pack-receipt"))
    assert receipts == 1


async def test_a_webhook_with_the_wrong_amount_is_rejected(platform, session, make_merchant, make_brand, razorpay):
    brand = await make_brand(await make_merchant("hooked@packs.example.com"), "Hooked", plan="PRO")
    started = (await platform.post(f"{PACKS}/AI_IMAGES_50/checkout", headers=brand.headers)).json()["data"]
    payment = _pay(razorpay, started["order_id"], "pay_low", amount=1)

    response = await _webhook(platform, payment, "evt_low")

    assert response.json()["data"]["result"] == "rejected"
    event = await session.scalar(select(BillingWebhookEvent).where(BillingWebhookEvent.provider_event_id == "evt_low"))
    assert "amount" in event.reason
    assert await _packs(session, brand.id) == []


async def test_a_trial_cannot_buy_packs(platform, make_merchant, make_brand, razorpay):
    brand = await make_brand(await make_merchant("trial@packs.example.com"), "Trial Packs", plan="TRIAL")

    response = await platform.post(f"{PACKS}/MESSAGES_1000/checkout", headers=brand.headers)

    assert response.status_code == 403 and razorpay["orders"] == {}


async def test_another_brand_cannot_confirm_my_pack(platform, session, make_merchant, make_brand, razorpay):
    mine = await make_brand(await make_merchant("mine@packs.example.com"), "Mine", plan="GROWTH")
    theirs = await make_brand(await make_merchant("theirs@packs.example.com"), "Theirs", plan="GROWTH")
    started = (await platform.post(f"{PACKS}/MESSAGES_1000/checkout", headers=mine.headers)).json()["data"]
    _pay(razorpay, started["order_id"], "pay_steal")

    response = await platform.post(f"{PACKS}/confirm", json=_signed(started["order_id"], "pay_steal"), headers=theirs.headers)

    assert response.status_code == 404
    assert await _packs(session, theirs.id) == [] and await _packs(session, mine.id) == []
