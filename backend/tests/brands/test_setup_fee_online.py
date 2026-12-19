"""Sign-up pays the setup fee and the first month together, online (from 19 Dec 2026). Razorpay faked.

One plan payment with the two amounts apart; the month is prepaid and starts when the store goes live.
"""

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
        if method == "GET" and path.startswith("/orders/") and path.endswith("/payments"):
            order_id = path.split("/")[2]
            return {"items": [p for p in state["payments"].values() if p["order_id"] == order_id]}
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


async def test_signing_up_pays_the_setup_fee_and_first_month_together(platform, session, make_merchant, make_brand, razorpay):
    brand = await make_brand(await make_merchant("fee@setup-online.example.com"), "Fee Shop", plan="BASIC")
    await _signing_up(session, brand.id)

    started = await platform.post(f"{FEE}/checkout", json={"plan_code": "PRO"}, headers=brand.headers)
    assert started.status_code == 200, started.text
    data = started.json()["data"]
    _pay(razorpay, data["order_id"], "pay_fee_1")
    confirmed = await platform.post(f"{FEE}/confirm", json=_signed(data["order_id"], "pay_fee_1"), headers=brand.headers)

    assert confirmed.status_code == 200, confirmed.text
    assert (data["amount"], data["setup_fee"], data["first_month"]) == (299900, 150000, 149900)  # ₹2,999 = ₹1,500 + ₹1,499
    assert razorpay["orders"][data["order_id"]]["notes"] == {
        "purpose": "signup", "tenant_id": str(brand.id), "plan_code": "PRO", "billing_period": "monthly",
        "setup_fee": "150000", "subscription": "149900",
    }  # fmt: skip
    sub, payments = await _state(session, brand.id)
    assert [(p.kind, p.amount, p.setup_fee_amount, p.subscription_amount, p.tax_amount, p.plan_code, p.billing_period)
            for p in payments] == [("plan", 299900, 150000, 149900, 0, "PRO", "monthly")]  # fmt: skip
    assert sub.setup_fee_paid_at is not None and in_setup(sub)  # still being built: the month has not started
    body = confirmed.json()["data"]
    assert body["subscription"]["setup_fee_paid"] is True and body["first_month_prepaid"] is True
    assert body["checkout_open"] is False

    again = await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)
    assert again.status_code == 409


async def test_basic_sign_up_is_1199(platform, session, make_merchant, make_brand, razorpay):
    brand = await make_brand(await make_merchant("basic@setup-online.example.com"), "Basic Shop", plan="BASIC")
    await _signing_up(session, brand.id)

    data = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]

    assert (data["amount"], data["setup_fee"], data["first_month"]) == (119900, 50000, 69900)


async def test_the_prepaid_month_starts_when_the_store_goes_live(platform, session, make_merchant, make_brand, razorpay):
    from datetime import datetime, timedelta, timezone

    from app.lifecycle import service as lifecycle

    brand = await make_brand(await make_merchant("live@setup-online.example.com"), "Live Shop", plan="BASIC")
    await _signing_up(session, brand.id)
    order_id = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]["order_id"]
    _pay(razorpay, order_id, "pay_live")
    await platform.post(f"{FEE}/confirm", json=_signed(order_id, "pay_live"), headers=brand.headers)
    # No second first-month charge while it is being built, even at review.
    await lifecycle.set_stage(session, brand.id, "REVIEW")
    await session.commit()
    blocked = await platform.post("/api/v1/brand/billing/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)
    assert blocked.status_code == 400 and "already paid" in blocked.json()["message"]

    before = datetime.now(timezone.utc)
    await lifecycle.set_stage(session, brand.id, "LIVE")
    await session.commit()

    sub, payments = await _state(session, brand.id)
    assert not in_setup(sub) and sub.status == "ACTIVE" and sub.billing_provider == "offline"
    assert sub.current_period_start >= before - timedelta(seconds=5)
    assert payments[0].period_start == sub.current_period_start and payments[0].period_end == sub.current_period_end
    assert sub.current_period_end - sub.current_period_start >= timedelta(days=28)
    # Going live again changes nothing.
    await lifecycle.set_stage(session, brand.id, "LIVE")
    await session.commit()
    sub2, _ = await _state(session, brand.id)
    assert sub2.current_period_end == sub.current_period_end


async def test_an_order_made_before_the_change_still_records_the_setup_fee(platform, session, make_merchant, make_brand, razorpay):
    brand = await make_brand(await make_merchant("legacy@setup-online.example.com"), "Legacy Shop", plan="BASIC")
    await _signing_up(session, brand.id)
    razorpay["orders"]["order_old"] = {
        "id": "order_old", "amount": 50000, "currency": "INR",
        "notes": {"purpose": "setup_fee", "tenant_id": str(brand.id), "plan_code": "BASIC"},
    }  # fmt: skip
    _pay(razorpay, "order_old", "pay_old")

    response = await platform.post(f"{FEE}/confirm", json=_signed("order_old", "pay_old"), headers=brand.headers)

    assert response.status_code == 200, response.text
    sub, payments = await _state(session, brand.id)
    assert [(p.kind, p.amount) for p in payments] == [("setup_fee", 50000)] and in_setup(sub)
    assert response.json()["data"]["first_month_prepaid"] is False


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
    assert len(payments) == 1 and payments[0].kind == "plan" and in_setup(sub)


async def test_yearly_sign_up_takes_the_setup_fee_and_first_year(platform, session, make_merchant, make_brand, razorpay):
    brand = await make_brand(await make_merchant("yearly@setup-online.example.com"), "Yearly Shop", plan="BASIC")
    await _signing_up(session, brand.id)

    data = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC", "billing_period": "yearly"}, headers=brand.headers)).json()["data"]
    _pay(razorpay, data["order_id"], "pay_year")
    await platform.post(f"{FEE}/confirm", json=_signed(data["order_id"], "pay_year"), headers=brand.headers)

    assert (data["amount"], data["setup_fee"], data["first_month"]) == (50000 + 768900, 50000, 768900)
    _, payments = await _state(session, brand.id)
    assert [(p.billing_period, p.setup_fee_amount, p.subscription_amount) for p in payments] == [("yearly", 50000, 768900)]
