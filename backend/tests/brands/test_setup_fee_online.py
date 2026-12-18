"""Sign-up pays only the one-time setup fee, online (user, 2026-12-19). Razorpay faked."""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.subscriptions import billing
from app.subscriptions.models import BrandSubscription, PlanPayment
from app.subscriptions.service import in_setup

KEY_SECRET = "platform-key-secret"
WEBHOOK_SECRET = "billing-webhook-secret"
FEE = "/api/v1/brand/billing/setup-fee"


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
            state["orders"][order_id] = {"id": order_id, **body}
            return state["orders"][order_id]
        if method == "GET" and path.startswith("/orders/"):
            return state["orders"][path.split("/")[2]]
        if method == "GET" and path.startswith("/payments/"):
            return state["payments"][path.split("/")[2]]
        raise AssertionError(path)

    monkeypatch.setattr(billing, "_call", fake_call)
    return state


def _pay(state, order_id: str, payment_id: str, *, amount: int | None = None, status="captured") -> dict:
    order = state["orders"][order_id]
    payment = {
        "id": payment_id, "order_id": order_id, "amount": order["amount"] if amount is None else amount,
        "currency": "INR", "status": status, "notes": order["notes"], "created_at": 1795000000,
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


async def _state(session, brand_id):
    session.expire_all()
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand_id))
    payments = (await session.scalars(select(PlanPayment).where(PlanPayment.tenant_id == brand_id))).all()
    return sub, payments


async def _signing_up(session, brand_id):
    """As a store registered on ecommee.online: on trial, billed by hand, no setup fee yet."""
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand_id))
    sub.status, sub.billing_provider, sub.setup_fee_paid_at = "TRIALING", "manual", None
    await session.commit()


async def test_signing_up_pays_only_the_setup_fee(platform, session, make_merchant, make_brand, razorpay):
    brand = await make_brand(await make_merchant("fee@setup-online.example.com"), "Fee Shop", plan="BASIC")
    await _signing_up(session, brand.id)

    started = await platform.post(f"{FEE}/checkout", json={"plan_code": "PRO"}, headers=brand.headers)
    assert started.status_code == 200, started.text
    data = started.json()["data"]
    pro_fee = (await platform.get("/api/v1/plans")).json()["data"]
    _pay(razorpay, data["order_id"], "pay_fee_1")
    confirmed = await platform.post(f"{FEE}/confirm", json=_signed(data["order_id"], "pay_fee_1"), headers=brand.headers)

    assert confirmed.status_code == 200, confirmed.text
    assert data["amount"] == next(p["setup_fee"] for p in pro_fee if p["code"] == "PRO")
    assert razorpay["orders"][data["order_id"]]["notes"] == {"purpose": "setup_fee", "tenant_id": str(brand.id), "plan_code": "PRO"}
    sub, payments = await _state(session, brand.id)
    assert [(p.kind, p.amount, p.provider, p.reference) for p in payments] == [("setup_fee", data["amount"], "razorpay", "pay_fee_1")]
    assert sub.setup_fee_paid_at is not None and in_setup(sub)
    assert confirmed.json()["data"]["subscription"]["setup_fee_paid"] is True

    again = await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)
    assert again.status_code == 409


async def test_only_basic_or_pro(platform, session, make_merchant, make_brand, razorpay):
    brand = await make_brand(await make_merchant("custom@setup-online.example.com"), "Custom Shop", plan="BASIC")
    await _signing_up(session, brand.id)
    response = await platform.post(f"{FEE}/checkout", json={"plan_code": "CUSTOM"}, headers=brand.headers)
    assert response.status_code == 400
    assert razorpay["orders"] == {}


async def test_a_forged_or_short_payment_records_nothing(platform, session, make_merchant, make_brand, razorpay):
    brand = await make_brand(await make_merchant("forge@setup-online.example.com"), "Forge Shop", plan="BASIC")
    await _signing_up(session, brand.id)
    order_id = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]["order_id"]

    _pay(razorpay, order_id, "pay_forged")
    forged = await platform.post(f"{FEE}/confirm", json={**_signed(order_id, "pay_forged"), "razorpay_signature": "0" * 64}, headers=brand.headers)
    _pay(razorpay, order_id, "pay_short", amount=100)
    short = await platform.post(f"{FEE}/confirm", json=_signed(order_id, "pay_short"), headers=brand.headers)
    _pay(razorpay, order_id, "pay_auth", status="authorized")
    authorized = await platform.post(f"{FEE}/confirm", json=_signed(order_id, "pay_auth"), headers=brand.headers)

    assert forged.status_code == 400 and short.status_code == 400 and authorized.status_code == 400
    sub, payments = await _state(session, brand.id)
    assert payments == [] and sub.setup_fee_paid_at is None


async def test_another_brands_order_records_nothing(platform, session, make_merchant, make_brand, razorpay):
    payer = await make_brand(await make_merchant("payer@setup-online.example.com"), "Payer Shop", plan="BASIC")
    other = await make_brand(await make_merchant("other@setup-online.example.com"), "Other Shop", plan="BASIC")
    await _signing_up(session, payer.id)
    await _signing_up(session, other.id)
    order_id = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=payer.headers)).json()["data"]["order_id"]
    _pay(razorpay, order_id, "pay_theirs")

    response = await platform.post(f"{FEE}/confirm", json=_signed(order_id, "pay_theirs"), headers=other.headers)

    assert response.status_code == 400
    _, payments = await _state(session, other.id)
    assert payments == []


async def test_webhook_and_confirm_together_record_one_payment(platform, session, make_merchant, make_brand, razorpay):
    brand = await make_brand(await make_merchant("twice@setup-online.example.com"), "Twice Shop", plan="BASIC")
    await _signing_up(session, brand.id)
    order_id = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]["order_id"]
    payment = _pay(razorpay, order_id, "pay_twice")

    first = await _webhook(platform, payment, "evt_fee_1")
    retry = await _webhook(platform, payment, "evt_fee_1")
    second = await _webhook(platform, payment, "evt_fee_2")
    confirmed = await platform.post(f"{FEE}/confirm", json=_signed(order_id, "pay_twice"), headers=brand.headers)

    assert first.status_code == retry.status_code == second.status_code == 200
    assert confirmed.status_code == 200, confirmed.text
    sub, payments = await _state(session, brand.id)
    assert len(payments) == 1 and payments[0].kind == "setup_fee" and in_setup(sub)
