"""Regression tests for the payment defects found in the 20 Dec 2026 launch audit. Razorpay faked.

1. Duplicate sign-up payments: a second click reused the open order; a second paid order
   is kept as a duplicate for refund, never a second setup fee, month or commission.
2. No charge right after go-live: the prepaid month runs first (Basic, Pro, Custom).
3. Manual payments during setup wait for go-live, like the sign-up payment.
4. Webhooks find sign-up payments by order id, without payment notes; a reconcile job
   catches payments neither the browser nor the webhook reported.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.subscriptions import billing, setup_fee
from app.subscriptions.models import BrandSubscription, PlanPayment, SignupOrder
from app.subscriptions.service import in_setup

KEY_SECRET = "platform-key-secret"
WEBHOOK_SECRET = "billing-webhook-secret"
FEE = "/api/v1/brand/billing/setup-fee"
BILLING = "/api/v1/brand/billing"
ADMIN = "/api/v1/platform/admin"


@pytest.fixture
def rzp(monkeypatch):
    """Razorpay: orders, payments and subscriptions, kept in memory."""
    settings = get_settings()
    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_Platform1")
    monkeypatch.setattr(settings, "razorpay_key_secret", KEY_SECRET)
    monkeypatch.setattr(settings, "razorpay_billing_webhook_secret", WEBHOOK_SECRET)
    state = {"orders": {}, "payments": {}, "subs": {}, "calls": []}

    async def fake_call(method, path, body=None):
        state["calls"].append((method, path, body))
        parts = path.split("/")
        if method == "POST" and path == "/orders":
            order_id = f"order_{len(state['orders']) + 1}"
            state["orders"][order_id] = {"id": order_id, "status": "created", **body}
            return state["orders"][order_id]
        if method == "GET" and path.startswith("/orders/") and path.endswith("/payments"):
            return {"items": [p for p in state["payments"].values() if p["order_id"] == parts[2]]}
        if method == "GET" and path.startswith("/orders/"):
            return state["orders"][parts[2]]
        if method == "GET" and path.startswith("/payments/"):
            return state["payments"][parts[2]]
        if path == "/plans":
            return {"id": f"plan_{body['notes']['plan_code']}_{body['period']}"}
        if method == "POST" and path == "/subscriptions":
            sub_id = f"sub_{len(state['subs']) + 1}"
            state["subs"][sub_id] = {"id": sub_id, "status": "created", "notes": body["notes"], "start_at": body.get("start_at")}
            return state["subs"][sub_id]
        if method == "GET" and path.startswith("/subscriptions?"):
            return {"items": list(state["subs"].values())}
        if method == "GET" and path.startswith("/subscriptions/"):
            return state["subs"][parts[2]]
        raise AssertionError(path)

    monkeypatch.setattr(billing, "_call", fake_call)
    return state


def _pay(state, order_id: str, payment_id: str, *, notes: bool = True, created_at: int = 1795000000) -> dict:
    """Razorpay captures a payment on the order. notes=False: Razorpay did not copy the order's notes."""
    order = state["orders"][order_id]
    payment = {
        "id": payment_id, "entity": "payment", "order_id": order_id, "amount": order["amount"], "currency": "INR",
        "status": "captured", "notes": order["notes"] if notes else [], "created_at": created_at,
    }  # fmt: skip
    state["payments"][payment_id] = payment
    order["status"] = "paid"
    return payment


def _signed(order_id: str, payment_id: str) -> dict:
    sig = hmac.new(KEY_SECRET.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    return {"razorpay_order_id": order_id, "razorpay_payment_id": payment_id, "razorpay_signature": sig}


async def _webhook(platform, payment: dict, event_id: str, event: str = "payment.captured", order: dict | None = None):
    payload = {"payment": {"entity": payment}} | ({"order": {"entity": order}} if order else {})
    body = json.dumps({"event": event, "created_at": 1795000000, "payload": payload}).encode()
    sig = hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return await platform.post(
        "/api/v1/billing/razorpay/webhook", content=body,
        headers={"Content-Type": "application/json", "X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": event_id},
    )  # fmt: skip


async def _signing_up(session, brand_id):
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand_id))
    sub.status, sub.billing_provider, sub.setup_fee_paid_at = "TRIALING", "manual", None
    await session.commit()


async def _brand(session, make_merchant, make_brand, name: str):
    brand = await make_brand(await make_merchant(f"{name.lower()}@launch.example.com"), f"{name} Shop", plan="BASIC")
    await _signing_up(session, brand.id)
    return brand


async def _payments(session, brand_id) -> list[PlanPayment]:
    query = select(PlanPayment).where(PlanPayment.tenant_id == brand_id).execution_options(populate_existing=True)
    return list((await session.scalars(query)).all())


async def _sub(session, brand_id) -> BrandSubscription:
    query = select(BrandSubscription).where(BrandSubscription.tenant_id == brand_id).execution_options(populate_existing=True)
    return await session.scalar(query)


async def _orders(session, brand_id) -> list[SignupOrder]:
    query = select(SignupOrder).where(SignupOrder.tenant_id == brand_id).order_by(SignupOrder.created_at)
    return list((await session.scalars(query.execution_options(populate_existing=True))).all())


async def _go_live(session, brand_id):
    from app.lifecycle import service as lifecycle

    await lifecycle.set_stage(session, brand_id, "LIVE")
    await session.commit()


# ----------------------------------------------------- 1. duplicate sign-up payments


async def test_clicking_pay_again_reuses_the_open_order(platform, session, make_merchant, make_brand, rzp):
    brand = await _brand(session, make_merchant, make_brand, "Again")

    first = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]
    second = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]

    assert first["order_id"] == second["order_id"]
    assert len(rzp["orders"]) == 1
    assert [o.status for o in await _orders(session, brand.id)] == ["OPEN"]


async def test_concurrent_clicks_make_one_order(engine, session, make_merchant, make_brand, rzp):
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from app.tenants.models import Tenant

    brand = await _brand(session, make_merchant, make_brand, "Racing")
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async def click():
        async with factory() as own:
            tenant = await own.get(Tenant, brand.id)
            return (await setup_fee.start_checkout(own, tenant, "PRO"))["order_id"]

    ids = await asyncio.gather(*(click() for _ in range(4)))

    assert len(set(ids)) == 1 and len(rzp["orders"]) == 1
    assert [o.status for o in await _orders(session, brand.id)] == ["OPEN"]


async def test_a_paid_old_order_is_recorded_not_replaced(platform, session, make_merchant, make_brand, rzp):
    """Paid in another tab, then Pay clicked again: the payment is recorded, no new order made."""
    brand = await _brand(session, make_merchant, make_brand, "Tabbed")
    order_id = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]["order_id"]
    _pay(rzp, order_id, "pay_tab")

    again = await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)

    assert again.status_code == 409 and again.json()["error"]["code"] == "ALREADY_PAID"
    assert len(rzp["orders"]) == 1
    payments = await _payments(session, brand.id)
    assert [(p.amount, p.setup_fee_amount, p.awaiting_go_live) for p in payments] == [(119900, 50000, True)]


async def test_a_second_paid_order_is_kept_as_a_duplicate_not_charged_twice(platform, session, make_merchant, make_brand, rzp):
    """The audit's defect: Basic order in one tab, Pro order in another, both paid."""
    brand = await _brand(session, make_merchant, make_brand, "Double")
    basic = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]["order_id"]
    pro = (await platform.post(f"{FEE}/checkout", json={"plan_code": "PRO"}, headers=brand.headers)).json()["data"]["order_id"]
    assert basic != pro
    _pay(rzp, pro, "pay_pro")
    _pay(rzp, basic, "pay_basic")

    ok = await platform.post(f"{FEE}/confirm", json=_signed(pro, "pay_pro"), headers=brand.headers)
    dup = await platform.post(f"{FEE}/confirm", json=_signed(basic, "pay_basic"), headers=brand.headers)
    dup_again = await _webhook(platform, rzp["payments"]["pay_basic"], "evt_dup")

    assert ok.status_code == 200, ok.text
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "DUPLICATE_PAYMENT"
    assert dup_again.status_code == 200
    payments = await _payments(session, brand.id)
    assert [(p.plan_code, p.amount, p.setup_fee_amount) for p in payments] == [("PRO", 199900, 50000)]
    rows = {o.razorpay_order_id: o for o in await _orders(session, brand.id)}
    assert rows[pro].status == "PAID" and rows[basic].status == "DUPLICATE"
    assert rows[basic].razorpay_payment_id == "pay_basic" and rows[basic].resolved_at is None
    # Recorded for the team, with an audit event.
    from app.subscriptions.audit import PlatformAuditEvent

    events = (await session.scalars(select(PlatformAuditEvent).where(PlatformAuditEvent.action == "billing.duplicate_signup_payment"))).all()
    assert len(events) == 1 and "pay_basic" in events[0].summary


async def test_the_team_lists_and_settles_duplicate_payments(platform, session, make_merchant, make_brand, rzp):
    admin = await make_merchant("ops@launch.example.com", platform_admin=True)
    brand = await _brand(session, make_merchant, make_brand, "Settle")
    a = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]["order_id"]
    b = (await platform.post(f"{FEE}/checkout", json={"plan_code": "PRO"}, headers=brand.headers)).json()["data"]["order_id"]
    _pay(rzp, a, "pay_a")
    _pay(rzp, b, "pay_b")
    await platform.post(f"{FEE}/confirm", json=_signed(a, "pay_a"), headers=brand.headers)
    await platform.post(f"{FEE}/confirm", json=_signed(b, "pay_b"), headers=brand.headers)

    listed = (await platform.get(f"{ADMIN}/billing/duplicate-payments", headers=admin.headers)).json()["data"]
    assert [(d["razorpay_payment_id"], d["amount"]) for d in listed] == [("pay_b", 199900)]
    no_ref = await platform.post(f"{ADMIN}/billing/duplicate-payments/{listed[0]['id']}/resolve", json={"resolution": "refunded"}, headers=admin.headers)
    done = await platform.post(
        f"{ADMIN}/billing/duplicate-payments/{listed[0]['id']}/resolve",
        json={"resolution": "refunded", "reference": "rfnd_1"}, headers=admin.headers,
    )  # fmt: skip
    twice = await platform.post(
        f"{ADMIN}/billing/duplicate-payments/{listed[0]['id']}/resolve",
        json={"resolution": "refunded", "reference": "rfnd_1"}, headers=admin.headers,
    )  # fmt: skip
    after = (await platform.get(f"{ADMIN}/billing/duplicate-payments", headers=admin.headers)).json()["data"]
    merchant = await platform.get(f"{ADMIN}/billing/duplicate-payments", headers=brand.headers)

    assert no_ref.status_code == 400
    assert done.status_code == 200 and done.json()["data"]["resolution"] == "refunded"
    assert twice.status_code == 409
    assert after == []
    assert merchant.status_code in (401, 403)


async def test_a_retry_after_a_failed_payment_works(platform, session, make_merchant, make_brand, rzp):
    brand = await _brand(session, make_merchant, make_brand, "Retry")
    order_id = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]["order_id"]
    rzp["payments"]["pay_fail"] = {
        "id": "pay_fail", "order_id": order_id, "amount": 119900, "currency": "INR", "status": "failed", "created_at": 1795000000,
    }  # fmt: skip
    failed = await platform.post(f"{FEE}/confirm", json=_signed(order_id, "pay_fail"), headers=brand.headers)
    again = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]
    _pay(rzp, order_id, "pay_ok")
    ok = await platform.post(f"{FEE}/confirm", json=_signed(order_id, "pay_ok"), headers=brand.headers)

    assert failed.status_code == 400
    assert again["order_id"] == order_id
    assert ok.status_code == 200, ok.text
    assert len(await _payments(session, brand.id)) == 1


async def test_a_duplicate_earns_the_partner_nothing_more(platform, session, make_merchant, make_brand, rzp):
    from app.partners import service as partners
    from app.partners.models import LedgerEntry

    await partners.seed_rules(session)
    partner = await partners.register(
        session, email="dup.partner@partners.example.com", password="partner-test-password", name="Dup Partner",
        phone=None, city="Kochi", invite_code=None, accept_terms=True,
    )  # fmt: skip
    partner.status, partner.approved_at = "active", datetime.now(timezone.utc)
    await session.commit()
    partner_id, code = partner.id, partner.referral_code
    owner = await make_merchant("dup.customer@launch.example.com")
    brand = await make_brand(owner, "Dup Customer", plan="TRIAL", partner_code=code)
    await _signing_up(session, brand.id)
    a = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]["order_id"]
    b = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC", "billing_period": "yearly"}, headers=brand.headers)).json()["data"]["order_id"]
    now = int(datetime.now(timezone.utc).timestamp())  # after the commission rules took effect
    _pay(rzp, a, "pay_p1", created_at=now)
    _pay(rzp, b, "pay_p2", created_at=now)
    first = await _webhook(platform, rzp["payments"]["pay_p1"], "evt_p1")
    second = await _webhook(platform, rzp["payments"]["pay_p2"], "evt_p2")
    assert first.json()["data"]["result"] == "applied", first.text
    assert second.json()["data"]["result"] == "applied", second.text

    session.expire_all()
    entries = (await session.scalars(select(LedgerEntry).where(LedgerEntry.partner_id == partner_id))).all()
    assert [(e.kind, e.amount) for e in entries] == [("sales_commission", 15000)]
    assert len(await _payments(session, brand.id)) == 1


# ------------------------------------------------- 4. webhooks without payment notes


async def test_the_webhook_records_a_sign_up_payment_without_notes(platform, session, make_merchant, make_brand, rzp):
    """The browser closed before confirming, and Razorpay did not copy the order's notes onto the payment."""
    brand = await _brand(session, make_merchant, make_brand, "Closed")
    order_id = (await platform.post(f"{FEE}/checkout", json={"plan_code": "PRO"}, headers=brand.headers)).json()["data"]["order_id"]
    payment = _pay(rzp, order_id, "pay_nonotes", notes=False)

    captured = await _webhook(platform, payment, "evt_nn_1")
    paid = await _webhook(platform, payment, "evt_nn_2", event="order.paid", order=rzp["orders"][order_id])

    assert captured.json()["data"]["result"] == "applied", captured.text
    assert paid.json()["data"]["result"] == "ignored"  # already recorded from the first event
    payments = await _payments(session, brand.id)
    assert [(p.plan_code, p.amount, p.reference) for p in payments] == [("PRO", 199900, "pay_nonotes")]
    assert in_setup(await _sub(session, brand.id))


async def test_the_webhook_recognises_an_order_made_before_this_release(platform, session, make_merchant, make_brand, rzp):
    """No signup_orders row: the order's own notes (fetched from Razorpay) name the brand."""
    brand = await _brand(session, make_merchant, make_brand, "Older")
    rzp["orders"]["order_pre"] = {
        "id": "order_pre", "amount": 119900, "currency": "INR", "status": "created",
        "notes": {"purpose": "signup", "tenant_id": str(brand.id), "plan_code": "BASIC", "billing_period": "monthly",
                  "setup_fee": "50000", "subscription": "69900"},
    }  # fmt: skip
    payment = _pay(rzp, "order_pre", "pay_pre", notes=False)

    response = await _webhook(platform, payment, "evt_pre")

    assert response.json()["data"]["result"] == "applied", response.text
    assert [(p.amount, p.setup_fee_amount) for p in await _payments(session, brand.id)] == [(119900, 50000)]


async def test_confirm_and_webhook_at_the_same_moment_record_one_payment(engine, platform, session, make_merchant, make_brand, rzp):
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    brand = await _brand(session, make_merchant, make_brand, "Together")
    order_id = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]["order_id"]
    payment = _pay(rzp, order_id, "pay_same", notes=False)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async def arrive(via: str):
        async with factory() as own:
            outcome, _, _ = await setup_fee.process_payment(own, order_id, dict(payment), via=via)
            await own.commit()
            return outcome

    outcomes = await asyncio.gather(arrive("confirm"), arrive("webhook"), arrive("webhook"), arrive("reconcile"))

    assert sorted(outcomes) == ["applied", "duplicate", "duplicate", "duplicate"]
    assert len(await _payments(session, brand.id)) == 1


async def test_reconcile_records_a_payment_nobody_reported(platform, session, make_merchant, make_brand, rzp):
    brand = await _brand(session, make_merchant, make_brand, "Silent")
    order_id = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]["order_id"]
    _pay(rzp, order_id, "pay_silent", notes=False)

    too_soon = await setup_fee.reconcile(session)
    later = await setup_fee.reconcile(session, now=datetime.now(timezone.utc) + timedelta(minutes=10))
    again = await setup_fee.reconcile(session, now=datetime.now(timezone.utc) + timedelta(minutes=11))

    assert too_soon["checked"] == 0  # the browser and the webhook get their chance first
    assert later == {"checked": 1, "applied": 1, "duplicate_payment": 0}
    assert again["checked"] == 0
    payments = await _payments(session, brand.id)
    assert [(p.amount, p.reference, p.awaiting_go_live) for p in payments] == [(119900, "pay_silent", True)]
    assert [o.paid_via for o in await _orders(session, brand.id)] == ["reconcile"]


# ---------------------------------------------- 2. the prepaid month, then no early charge


@pytest.mark.parametrize("plan_code,total", [("BASIC", 119900), ("PRO", 199900)])
async def test_the_first_month_starts_at_go_live_and_nothing_is_due_after(plan_code, total, platform, session, make_merchant, make_brand, rzp):
    brand = await _brand(session, make_merchant, make_brand, f"Golive{plan_code}")
    order_id = (await platform.post(f"{FEE}/checkout", json={"plan_code": plan_code}, headers=brand.headers)).json()["data"]["order_id"]
    _pay(rzp, order_id, f"pay_{plan_code}", created_at=int((datetime.now(timezone.utc) - timedelta(days=7)).timestamp()))
    await platform.post(f"{FEE}/confirm", json=_signed(order_id, f"pay_{plan_code}"), headers=brand.headers)

    before = datetime.now(timezone.utc)
    await _go_live(session, brand.id)
    read = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    early = await platform.post(f"{BILLING}/checkout", json={"plan_code": plan_code, "billing_period": "monthly"}, headers=brand.headers)

    sub = await _sub(session, brand.id)
    payments = await _payments(session, brand.id)
    # Paid 7 days ago, live today: the month runs from today; the receipt keeps the payment date.
    assert sub.status == "ACTIVE" and sub.current_period_start >= before - timedelta(seconds=5)
    assert payments[0].paid_at < before - timedelta(days=6) and payments[0].period_start == sub.current_period_start
    assert payments[0].amount == total and not payments[0].awaiting_go_live
    assert early.status_code == 400 and early.json()["error"]["code"] == "PAYMENT_NOT_DUE"
    assert read["payment_opens_at"] is not None
    assert not [c for c in rzp["calls"] if c[1] == "/subscriptions"]


async def test_pro_upgrade_from_basic_is_still_allowed_after_go_live(platform, session, make_merchant, make_brand, rzp):
    brand = await _brand(session, make_merchant, make_brand, "Upgrade")
    order_id = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]["order_id"]
    _pay(rzp, order_id, "pay_up")
    await platform.post(f"{FEE}/confirm", json=_signed(order_id, "pay_up"), headers=brand.headers)
    await _go_live(session, brand.id)

    # The ordinary checkout would charge the full price; the move takes the unused days off.
    full_price = await platform.post(f"{BILLING}/checkout", json={"plan_code": "PRO", "billing_period": "monthly"}, headers=brand.headers)
    shown = (await platform.post(f"{BILLING}/change/preview", json={"upgrade": "monthly"}, headers=brand.headers)).json()["data"]
    upgrade = await platform.post(
        f"{BILLING}/change", json={"upgrade": "monthly", "pay_now": shown["pay_now"], "recurring": shown["recurring"]}, headers=brand.headers
    )

    assert full_price.status_code == 400
    assert upgrade.status_code == 200, upgrade.text
    assert upgrade.json()["data"]["checkout"]["subscription_id"]
    assert shown["credit"] == 69900 and shown["pay_now"] == 149900 - 69900  # live today: the whole month is unused


async def test_autopay_set_up_near_the_end_charges_at_the_end_and_keeps_the_paid_month(platform, session, make_merchant, make_brand, rzp):
    brand = await _brand(session, make_merchant, make_brand, "Renew")
    order_id = (await platform.post(f"{FEE}/checkout", json={"plan_code": "PRO"}, headers=brand.headers)).json()["data"]["order_id"]
    _pay(rzp, order_id, "pay_renew")
    await platform.post(f"{FEE}/confirm", json=_signed(order_id, "pay_renew"), headers=brand.headers)
    await _go_live(session, brand.id)
    sub = await _sub(session, brand.id)
    end = datetime.now(timezone.utc) + timedelta(days=2)
    sub.current_period_end = end
    await session.commit()

    started = await platform.post(f"{BILLING}/checkout", json={"plan_code": "PRO", "billing_period": "monthly"}, headers=brand.headers)
    assert started.status_code == 200, started.text
    create = next(c for c in rzp["calls"] if c[1] == "/subscriptions")
    assert create[2]["start_at"] == int(end.timestamp())
    sub_id = started.json()["data"]["subscription_id"]
    sig = hmac.new(KEY_SECRET.encode(), f"pay_m2|{sub_id}".encode(), hashlib.sha256).hexdigest()
    confirmed = await platform.post(
        f"{BILLING}/confirm",
        json={"razorpay_payment_id": "pay_m2", "razorpay_subscription_id": sub_id, "razorpay_signature": sig},
        headers=brand.headers,
    )  # fmt: skip

    assert confirmed.status_code == 200, confirmed.text
    after = await _sub(session, brand.id)
    assert after.status == "ACTIVE" and abs((after.current_period_end - end).total_seconds()) < 2
    assert after.billing_provider == "razorpay"


# ----------------------------------------------- 3. manual payments wait for go-live


async def test_a_manual_payment_during_setup_waits_for_go_live(platform, session, make_merchant, make_brand, rzp):
    from app.lifecycle import service as lifecycle

    admin = await make_merchant("ops-manual@launch.example.com", platform_admin=True)
    brand = await _brand(session, make_merchant, make_brand, "Manual")
    paid_at = datetime.now(timezone.utc) - timedelta(days=10)
    await lifecycle.get_setup(session, brand.id)
    await session.commit()

    response = await platform.post(
        f"{ADMIN}/brands/{brand.id}/payments",
        json={"plan_code": "BASIC", "billing_period": "monthly", "amount": 119900, "reference": "UPI-SETUP-1",
              "paid_at": paid_at.isoformat(), "setup_fee_amount": 50000},
        headers=admin.headers,
    )  # fmt: skip
    same_again = await platform.post(
        f"{ADMIN}/brands/{brand.id}/payments",
        json={"plan_code": "BASIC", "billing_period": "monthly", "amount": 119900, "reference": "UPI-SETUP-1",
              "paid_at": paid_at.isoformat(), "setup_fee_amount": 50000},
        headers=admin.headers,
    )  # fmt: skip
    setting_up = in_setup(await _sub(session, brand.id))
    blocked = await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)
    before = datetime.now(timezone.utc)
    await _go_live(session, brand.id)

    assert response.status_code == 201, response.text
    assert same_again.status_code in (200, 201) and len(await _payments(session, brand.id)) == 1
    assert setting_up and blocked.status_code == 400
    sub = await _sub(session, brand.id)
    [payment] = await _payments(session, brand.id)
    assert payment.paid_at <= paid_at + timedelta(seconds=1)  # the receipt date is when the money came
    assert sub.status == "ACTIVE" and sub.current_period_start >= before - timedelta(seconds=5)
    assert payment.period_start == sub.current_period_start and not payment.awaiting_go_live


async def test_a_manual_payment_for_a_live_store_starts_at_once(platform, session, make_merchant, make_brand, rzp):
    admin = await make_merchant("ops-live@launch.example.com", platform_admin=True)
    brand = await _brand(session, make_merchant, make_brand, "Golivemanual")
    from app.lifecycle import service as lifecycle

    await lifecycle.get_setup(session, brand.id)
    await session.commit()

    response = await platform.post(
        f"{ADMIN}/brands/{brand.id}/payments",
        json={"plan_code": "BASIC", "billing_period": "monthly", "amount": 119900, "reference": "UPI-LIVE-1",
              "paid_at": datetime.now(timezone.utc).isoformat(), "setup_fee_amount": 50000, "start_now": True},
        headers=admin.headers,
    )  # fmt: skip

    assert response.status_code == 201, response.text
    sub = await _sub(session, brand.id)
    assert sub.status == "ACTIVE" and not (await _payments(session, brand.id))[0].awaiting_go_live


async def test_custom_pays_its_quote_at_sign_up_and_starts_at_go_live(platform, session, make_merchant, make_brand, rzp):
    admin = await make_merchant("ops-custom@launch.example.com", platform_admin=True)
    brand = await _brand(session, make_merchant, make_brand, "Customsign")
    terms = {
        "monthly_price": 199900, "yearly_price": 1999000, "setup_fee": 999900, "product_limit": 500, "staff_limit": 5,
        "published_look_limit": 3, "monthly_message_quota": 0, "monthly_ai_images": 0, "features": {}, "note": "Quote",
    }  # fmt: skip
    assert (await platform.put(f"{ADMIN}/brands/{brand.id}/custom-terms", json=terms, headers=admin.headers)).status_code == 200
    sub = await _sub(session, brand.id)
    from app.subscriptions.service import plan_by_code

    sub.plan_id = (await plan_by_code(session, "CUSTOM")).id
    await session.commit()

    data = (await platform.post(f"{FEE}/checkout", json={"plan_code": "CUSTOM"}, headers=brand.headers)).json()["data"]
    _pay(rzp, data["order_id"], "pay_custom")
    confirmed = await platform.post(f"{FEE}/confirm", json=_signed(data["order_id"], "pay_custom"), headers=brand.headers)
    await _go_live(session, brand.id)
    early = await platform.post(f"{BILLING}/checkout", json={"plan_code": "CUSTOM"}, headers=brand.headers)

    assert (data["amount"], data["setup_fee"], data["first_month"]) == (1199800, 999900, 199900)  # ₹11,998
    assert confirmed.status_code == 200, confirmed.text
    assert (await _sub(session, brand.id)).status == "ACTIVE"
    assert early.status_code == 400 and early.json()["error"]["code"] == "PAYMENT_NOT_DUE"


async def test_custom_sign_up_is_refused_for_a_brand_not_on_custom(platform, session, make_merchant, make_brand, rzp):
    brand = await _brand(session, make_merchant, make_brand, "Notcustom")
    response = await platform.post(f"{FEE}/checkout", json={"plan_code": "CUSTOM"}, headers=brand.headers)
    assert response.status_code == 400 and rzp["orders"] == {}


async def test_one_open_order_per_brand_is_enforced_by_the_database(session, make_merchant, make_brand):
    from sqlalchemy.exc import IntegrityError

    brand = await make_brand(await make_merchant("dbguard@launch.example.com"), "Dbguard", plan="BASIC")
    common = dict(tenant_id=brand.id, plan_code="BASIC", billing_period="monthly", amount=119900, setup_fee=50000, subscription_amount=69900)
    session.add(SignupOrder(razorpay_order_id="order_x1", **common))
    await session.commit()
    session.add(SignupOrder(razorpay_order_id="order_x2", **common))
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()
    count = await session.scalar(select(func.count()).select_from(SignupOrder).where(SignupOrder.tenant_id == brand.id))
    await session.rollback()
    assert count == 1
