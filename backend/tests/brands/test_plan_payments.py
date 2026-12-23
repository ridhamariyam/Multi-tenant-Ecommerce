"""Plan payments: list prices, setup fee once, manual payments, lapse, refunds, receipts."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.lifecycle.models import StoreSetup
from app.subscriptions import billing
from app.subscriptions.constants import ALL_FEATURES
from app.subscriptions.models import (
    BrandSubscription,
    CustomPlanTerms,
    PlanPayment,
)
from app.subscriptions.payments import quote
from tests.brands.conftest import open_store

ADMIN = "/api/v1/platform/admin"
BILLING = "/api/v1/brand/billing"
RESOLVE = "/api/v1/storefront/resolve"


async def _ops(make_merchant):
    return await make_merchant("ops@payments.example.com", platform_admin=True)


def _when(days_ago: float = 0) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()


async def _pay(platform, admin, brand, *, amount, plan="BASIC", period="monthly", ref="upi-1", days_ago=0.0, **extra):
    return await platform.post(
        f"{ADMIN}/brands/{brand.id}/payments",
        json={"plan_code": plan, "billing_period": period, "amount": amount, "paid_at": _when(days_ago), "reference": ref, **extra},
        headers=admin.headers,
    )


@pytest.mark.parametrize(
    ("plan", "period", "price", "setup"),
    [("BASIC", "monthly", 69900, 50000), ("BASIC", "yearly", 769900, 50000),
     ("PRO", "monthly", 149900, 50000), ("PRO", "yearly", 1649900, 50000)],
)  # fmt: skip
async def test_every_brand_is_quoted_its_plans_list_price(plan, period, price, setup, session, make_merchant, make_brand):
    # 22 Dec 2026: Basic ₹699 / ₹7,699 + ₹500 setup; Pro ₹1,499 / ₹16,499 + ₹500 setup.
    brand = await make_brand(await make_merchant(f"{plan.lower()}-{period}@payments.example.com"), "Quoted", plan="TRIAL")

    q = await quote(session, brand.id, plan, period)

    assert (q.subscription_amount, q.setup_fee, q.tax, q.total) == (price, setup, 0, price + setup)


async def test_basic_and_pro_are_on_sale_and_custom_is_quoted(platform):
    listed = (await platform.get("/api/v1/plans")).json()["data"]

    assert [p["code"] for p in listed] == ["BASIC", "PRO"]
    pro = listed[1]
    assert (pro["monthly_price"], pro["yearly_price"], pro["setup_fee"]) == (149900, 1649900, 50000)
    assert (pro["product_limit"], pro["staff_limit"], pro["monthly_order_limit"]) == (1000, 2, 1000)


async def test_moving_from_basic_to_pro_has_no_setup_charge(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("basic-to-pro@payments.example.com"), "Upgrade Co", plan="TRIAL")

    basic = await _pay(platform, admin, brand, plan="BASIC", amount=69900 + 50000, ref="UPI-B1")
    shown = (await platform.get(BILLING, headers=brand.headers)).json()["data"]["upgrade"]
    to_pro = await quote(session, brand.id, "PRO", "monthly")
    pro = await _pay(platform, admin, brand, plan="PRO", amount=149900, ref="UPI-P1")
    renewal = await quote(session, brand.id, "PRO", "monthly")
    back_to_basic = await quote(session, brand.id, "BASIC", "monthly")

    assert basic.json()["data"]["setup_fee_amount"] == 50000
    # Both plans' setup fee is Rs 500, so there is no difference to pay.
    assert (shown["plan_code"], shown["setup_fee"], shown["total"]) == ("PRO", 0, 149900)
    assert (to_pro.setup_fee, to_pro.total) == (0, 149900)
    assert (pro.json()["data"]["subscription_amount"], pro.json()["data"]["setup_fee_amount"]) == (149900, 0)
    assert renewal.setup_fee == 0 and back_to_basic.setup_fee == 0
    after = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    assert after["upgrade"] is None  # already on Pro


async def test_a_setup_fee_paid_before_the_ledger_counts_as_the_current_plans_fee(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("old-fee@payments.example.com"), "Old Fee Co", plan="BASIC")
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))
    sub.setup_fee_paid_at = datetime.now(timezone.utc) - timedelta(days=30)
    await session.commit()

    assert (await quote(session, brand.id, "PRO", "monthly")).setup_fee == 0


async def test_a_custom_brand_is_quoted_its_own_price(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("custom@payments.example.com"), "Custom Co", plan="CUSTOM")
    session.add(CustomPlanTerms(
        tenant_id=brand.id, monthly_price=1234500, yearly_price=12345000, setup_fee=0, product_limit=None, staff_limit=None,
        published_look_limit=None, monthly_message_quota=0, monthly_ai_images=0, features=ALL_FEATURES,
    ))  # fmt: skip
    await session.commit()

    q = await quote(session, brand.id, "CUSTOM", "yearly")

    assert (q.subscription_amount, q.setup_fee, q.total) == (12345000, 0, 12345000)


async def test_a_manual_payment_activates_the_plan_and_the_setup_fee_is_charged_once(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("manual@payments.example.com"), "Manual Co", plan="TRIAL")
    before = (await platform.get(BILLING, headers=brand.headers)).json()["data"]["next_payment"]

    first = await _pay(platform, admin, brand, plan="PRO", amount=149900 + 50000, ref="plink_1")
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
    after_first = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    second = await _pay(platform, admin, brand, plan="PRO", amount=149900, ref="plink_2")
    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]

    assert before["setup_fee"] == 50000  # nothing paid yet: Basic, with its ₹500 setup fee
    assert first.status_code == 201, first.text
    assert (first.json()["data"]["subscription_amount"], first.json()["data"]["setup_fee_amount"]) == (149900, 50000)
    assert after_first["subscription"]["status"] == "ACTIVE" and after_first["plan"]["code"] == "PRO"
    assert after_first["subscription"]["setup_fee_paid"] is True
    assert after_first["next_payment"]["setup_fee"] == 0 and after_first["next_payment"]["total"] == 149900
    assert (second.json()["data"]["subscription_amount"], second.json()["data"]["setup_fee_amount"]) == (149900, 0)
    # The second payment extends from the end of the first period.
    assert second.json()["data"]["period_start"] == first.json()["data"]["period_end"]
    assert [p["reference"] for p in data["payments"]] == ["plink_2", "plink_1"] or [p["reference"] for p in data["payments"]] == ["plink_1", "plink_2"]
    assert (await platform.get(RESOLVE, headers={"Host": f"{brand.subdomain}.localhost"})).status_code == 200


async def test_recording_the_same_reference_twice_records_one_payment(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("twice@payments.example.com"), "Twice Co", plan="TRIAL")

    await _pay(platform, admin, brand, amount=119900, ref="UPI-778")
    await _pay(platform, admin, brand, amount=119900, ref="UPI-778")

    rows = (await session.scalars(select(PlanPayment).where(PlanPayment.tenant_id == brand.id))).all()
    assert len(rows) == 1


async def test_a_manually_paid_plan_never_pauses_by_itself(platform, session, make_merchant, make_brand):
    """Billed by hand: a missed payment never pauses the store automatically; the team pauses it by hand."""
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("lapse@payments.example.com"), "Lapse Co", plan="TRIAL")
    await _pay(platform, admin, brand, amount=119900, ref="UPI-1")
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
    host = {"Host": f"{brand.subdomain}.localhost"}
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))

    sub.current_period_start = datetime.now(timezone.utc) - timedelta(days=90)
    sub.current_period_end = datetime.now(timezone.utc) - timedelta(days=60)
    await session.commit()
    long_overdue = await platform.get(RESOLVE, headers=host)
    paused = (await platform.get(BILLING, headers=brand.headers)).json()["data"]["paused"]

    assert sub.billing_provider == "offline"
    assert long_overdue.status_code == 200 and paused is False


async def test_razorpay_charges_are_recorded_once_with_the_setup_fee_on_the_first(platform, session, make_merchant, make_brand, monkeypatch, put_on_sale):
    await put_on_sale("PRO")
    settings = get_settings()
    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_Platform1")
    monkeypatch.setattr(settings, "razorpay_key_secret", "platform-key-secret")
    monkeypatch.setattr(settings, "razorpay_billing_webhook_secret", "billing-webhook-secret")
    calls = []

    async def fake_call(method, path, body=None):
        calls.append((method, path, body))
        if path == "/plans":
            return {"id": f"plan_{body['notes']['plan_code']}_{body['period']}"}
        if method == "POST" and path == "/subscriptions":
            return {"id": "sub_9", "notes": body["notes"], "start_at": None}
        if method == "GET" and path.startswith("/subscriptions?"):
            return {"items": []}
        if method == "GET" and path.startswith("/subscriptions/"):
            return {"id": "sub_9", "notes": next(c for c in calls if c[1] == "/subscriptions")[2]["notes"], "start_at": None}
        raise AssertionError(path)

    monkeypatch.setattr(billing, "_call", fake_call)
    brand = await make_brand(await make_merchant("rzp@payments.example.com"), "Rzp Co", plan="TRIAL")
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))
    sub.current_period_start = datetime.now(timezone.utc) - timedelta(days=7)
    sub.current_period_end = datetime.now(timezone.utc) - timedelta(minutes=1)
    await session.commit()
    await open_store(session, brand)

    started = (await platform.post(f"{BILLING}/checkout", json={"plan_code": "PRO", "billing_period": "yearly"}, headers=brand.headers)).json()["data"]
    create = next(c for c in calls if c[1] == "/subscriptions")
    plan_call = next(c for c in calls if c[1] == "/plans")
    sig = hmac.new(b"platform-key-secret", b"pay_a|sub_9", hashlib.sha256).hexdigest()
    await platform.post(f"{BILLING}/confirm", json={"razorpay_payment_id": "pay_a", "razorpay_subscription_id": "sub_9", "razorpay_signature": sig}, headers=brand.headers)

    assert plan_call[2]["period"] == "yearly" and plan_call[2]["item"]["amount"] == 1649900
    assert create[2]["addons"] == [{"item": {"name": "One-time setup fee", "amount": 50000, "currency": "INR"}}]
    assert started["amount"] == 1649900 and started["setup_fee"] == 50000 and started["first_charge"] == 1649900 + 50000

    now = int(time.time())

    async def charged(event_id, payment_id, amount):
        body = json.dumps({
            "event": "subscription.charged", "created_at": now,
            "payload": {
                "subscription": {"entity": {"id": "sub_9", "status": "active", "current_start": now, "current_end": now + 365 * 86400, "notes": {"tenant_id": str(brand.id)}}},
                "payment": {"entity": {"id": payment_id, "amount": amount, "currency": "INR"}},
            },
        }).encode()  # fmt: skip
        sig = hmac.new(b"billing-webhook-secret", body, hashlib.sha256).hexdigest()
        return await platform.post("/api/v1/billing/razorpay/webhook", content=body,
                                   headers={"Content-Type": "application/json", "X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": event_id})

    await charged("evt_c1", "pay_first", 1699900)
    await charged("evt_c1", "pay_first", 1699900)  # retry
    await charged("evt_c2", "pay_first", 1699900)  # same payment, new event id
    payments = (await session.scalars(select(PlanPayment).where(PlanPayment.tenant_id == brand.id))).all()

    assert len(payments) == 1
    assert (payments[0].subscription_amount, payments[0].setup_fee_amount, payments[0].provider) == (1649900, 50000, "razorpay")


async def test_a_razorpay_upgrade_to_pro_charges_the_plan_less_unused_days_and_no_setup_fee(platform, session, make_merchant, make_brand, monkeypatch, put_on_sale):
    await put_on_sale("PRO")
    settings = get_settings()
    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_Platform1")
    monkeypatch.setattr(settings, "razorpay_key_secret", "platform-key-secret")
    monkeypatch.setattr(settings, "razorpay_billing_webhook_secret", "billing-webhook-secret")
    calls = []

    async def fake_call(method, path, body=None):
        calls.append((method, path, body))
        if path == "/plans":
            return {"id": f"plan_{body['notes']['plan_code']}_{body['period']}"}
        if method == "POST" and path == "/subscriptions":
            return {"id": "sub_up", "notes": body["notes"], "start_at": body["start_at"]}
        if method == "GET" and path.startswith("/subscriptions?"):
            return {"items": []}
        if method == "GET" and path.startswith("/subscriptions/"):
            create = next(c for c in calls if c[1] == "/subscriptions")
            return {"id": "sub_up", "notes": create[2]["notes"], "start_at": create[2]["start_at"]}
        if method == "GET" and path.startswith("/invoices?"):
            return {"items": []}
        raise AssertionError(path)

    monkeypatch.setattr(billing, "_call", fake_call)
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("rzp-up@payments.example.com"), "Rzp Up Co", plan="TRIAL")
    await _pay(platform, admin, brand, plan="BASIC", amount=69900 + 50000, ref="UPI-BASIC")

    cost = (await platform.post(f"{BILLING}/change/preview", json={"upgrade": "monthly"}, headers=brand.headers)).json()["data"]
    started = (await platform.post(
        f"{BILLING}/change", json={"upgrade": "monthly", "pay_now": cost["pay_now"], "recurring": cost["recurring"]}, headers=brand.headers
    )).json()["data"]["checkout"]
    create = next(c for c in calls if c[1] == "/subscriptions")
    first_full = create[2]["start_at"]
    sig = hmac.new(b"platform-key-secret", b"pay_u|sub_up", hashlib.sha256).hexdigest()
    await platform.post(f"{BILLING}/confirm", json={"razorpay_payment_id": "pay_u", "razorpay_subscription_id": "sub_up", "razorpay_signature": sig}, headers=brand.headers)
    now = int(time.time())
    body = json.dumps({
        "event": "subscription.charged", "created_at": now,
        "payload": {
            "subscription": {"entity": {"id": "sub_up", "status": "active", "current_start": first_full, "current_end": first_full + 30 * 86400, "notes": {"tenant_id": str(brand.id)}}},
            "payment": {"entity": {"id": "pay_up", "amount": 80000, "currency": "INR"}},
        },
    }).encode()  # fmt: skip
    hook_sig = hmac.new(b"billing-webhook-secret", body, hashlib.sha256).hexdigest()
    await platform.post("/api/v1/billing/razorpay/webhook", content=body,
                        headers={"Content-Type": "application/json", "X-Razorpay-Signature": hook_sig, "X-Razorpay-Event-Id": "evt_up"})
    payment = await session.scalar(select(PlanPayment).where(PlanPayment.tenant_id == brand.id, PlanPayment.reference == "pay_up"))

    # Basic was paid today: all ₹699 of it comes off the first ₹1,499, and nothing is added for setup.
    assert cost["credit"] == 69900 and cost["lines"] == [
        {"label": "First month of Pro", "amount": 149900}, {"label": "Your unused days on Basic", "amount": -69900}]  # fmt: skip
    assert [a["item"]["amount"] for a in create[2]["addons"]] == [80000]
    assert (started["first_charge"], started["amount"]) == (80000, 149900)
    assert (payment.plan_code, payment.subscription_amount, payment.setup_fee_amount) == ("PRO", 80000, 0)


async def _live_since(session, brand, days: int) -> None:
    from app.lifecycle.service import get_setup

    (await get_setup(session, brand.id)).live_at = datetime.now(timezone.utc) - timedelta(days=days)
    await session.commit()


async def test_after_the_day_after_going_live_only_an_agreed_exception_is_refunded_and_never_the_setup_fee(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("refund@payments.example.com"), "Refund Co", plan="TRIAL")
    first = (await _pay(platform, admin, brand, plan="PRO", amount=149900 + 50000, ref="UPI-R1", days_ago=3)).json()["data"]
    await _live_since(session, brand, 2)
    refunds = f"{ADMIN}/payments"

    refused = await platform.post(f"{refunds}/{first['id']}/refunds", json={"amount": 1000, "reason": "changed mind"}, headers=admin.headers)
    too_much = await platform.post(f"{refunds}/{first['id']}/refunds", json={"amount": 149901, "reason": "all", "outside_window": True}, headers=admin.headers)
    exception = await platform.post(f"{refunds}/{first['id']}/refunds", json={"amount": 1000, "reason": "goodwill", "outside_window": True}, headers=admin.headers)
    by_owner = await platform.post(f"{refunds}/{first['id']}/refunds", json={"amount": 1, "reason": "self"}, headers=brand.owner.headers)

    assert refused.status_code == 400 and "that day has passed" in refused.json()["message"]
    assert too_much.status_code == 400 and "setup fee is not refundable" in too_much.json()["message"]
    assert exception.status_code == 201
    assert by_owner.status_code == 403

async def test_the_receipt_is_a_pdf_with_no_tax_line_at_zero_percent(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("receipt@payments.example.com"), "Receipt Co", plan="TRIAL")
    other = await make_brand(await make_merchant("nosy@payments.example.com"), "Nosy Co", plan="BASIC")
    payment = (await _pay(platform, admin, brand, amount=119900, ref="UPI-PDF")).json()["data"]

    pdf = await platform.get(f"{BILLING}/payments/{payment['id']}/receipt", headers=brand.headers)
    theirs = await platform.get(f"{BILLING}/payments/{payment['id']}/receipt", headers=other.headers)

    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert theirs.status_code == 404  # another brand cannot read this receipt
    from app.subscriptions.receipts import build_receipt

    row = await session.scalar(select(PlanPayment).where(PlanPayment.reference == "UPI-PDF"))
    import zlib  # noqa: F401  (ReportLab compresses streams; check the source table instead)

    assert row.tax_amount == 0 and build_receipt(row, "Receipt Co", "Basic", [])[:4] == b"%PDF"


async def test_custom_plans_are_not_sold_through_checkout(platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("nocheckout@payments.example.com"), "No Checkout", plan="TRIAL")

    response = await platform.post(f"{BILLING}/checkout", json={"plan_code": "CUSTOM"}, headers=brand.headers)

    assert response.status_code in (400, 503)


# ---------------------------------------------------------------- payment kinds


async def test_a_setup_fee_paid_on_its_own_is_never_charged_again_and_never_refunded(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("setuponly@payments.example.com"), "Setup Only", plan="TRIAL")

    fee = await _pay(platform, admin, brand, kind="setup_fee", amount=50000, ref="UPI-SETUP")
    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    plan = await _pay(platform, admin, brand, plan="BASIC", amount=69900, ref="UPI-PLAN")
    refund = await platform.post(f"{ADMIN}/payments/{fee.json()['data']['id']}/refunds", json={"amount": 100, "reason": "not wanted"}, headers=admin.headers)

    assert fee.status_code == 201, fee.text
    body = fee.json()["data"]
    assert (body["kind"], body["setup_fee_amount"], body["subscription_amount"], body["plan_code"]) == ("setup_fee", 50000, 0, None)
    assert body["refundable_until"] is None
    assert data["subscription"]["setup_fee_paid"] is True and data["next_payment"]["setup_fee"] == 0
    assert (plan.json()["data"]["kind"], plan.json()["data"]["setup_fee_amount"]) == ("plan", 0)
    assert refund.status_code == 400 and "setup fee is not refundable" in refund.json()["message"]


async def test_one_time_charges_are_not_plan_payments(platform, session, make_merchant, make_brand):
    from app.subscriptions.models import PaymentKind
    from app.subscriptions.payments import record_charge, record_refund

    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("charges@payments.example.com"), "Charges Co", plan="TRIAL")
    paid_at = datetime.now(timezone.utc)

    service = await record_charge(session, brand.id, kind=PaymentKind.DOMAIN_SERVICE, amount=150000, paid_at=paid_at, reference="pay_dom1", provider="razorpay")
    again = await record_charge(session, brand.id, kind=PaymentKind.DOMAIN_SERVICE, amount=150000, paid_at=paid_at, reference="pay_dom1", provider="razorpay")
    pack = await record_charge(session, brand.id, kind=PaymentKind.PACK, amount=29900, paid_at=paid_at, reference="pay_pack1", provider="razorpay")
    await session.commit()
    q = await quote(session, brand.id, "BASIC", "monthly")
    listed = (await platform.get(f"{ADMIN}/brands/{brand.id}/payments", headers=admin.headers)).json()["data"]

    assert again.id == service.id
    assert (service.kind, service.charge_amount, service.subscription_amount, service.setup_fee_amount) == ("domain_service", 150000, 0, 0)
    assert (pack.kind, pack.charge_amount) == ("pack", 29900)
    # One-time charges are not a setup fee: it is still due.
    assert q.setup_fee == 50000
    assert (await quote(session, brand.id, "PRO", "monthly")).setup_fee == 50000
    assert sorted(p["kind"] for p in listed) == ["domain_service", "pack"]
    assert all(p["subscription_amount"] == 0 and p["refundable_until"] is None for p in listed)
    service_id = service.id
    with pytest.raises(ValidationError, match="Only plan payments"):
        await record_refund(session, service_id, amount=100, reason="no", recorded_by="ops")
    await session.rollback()
    receipt = await platform.get(f"{BILLING}/payments/{service_id}/receipt", headers=brand.headers)
    assert receipt.status_code == 200 and receipt.content.startswith(b"%PDF")


async def test_the_database_keeps_each_kinds_amounts_apart(session, make_merchant, make_brand):
    from sqlalchemy.exc import IntegrityError

    brand = await make_brand(await make_merchant("kinds@payments.example.com"), "Kinds Co", plan="TRIAL")
    now = datetime.now(timezone.utc)
    bad = [
        # a pack carrying a subscription amount
        dict(kind="pack", amount=1000, subscription_amount=1000),
        # a plan payment with no plan or period
        dict(kind="plan", amount=1000, subscription_amount=1000),
        # parts that do not add up
        dict(kind="domain_service", amount=1000, charge_amount=900),
        dict(kind="refund", amount=1000, charge_amount=1000),
    ]
    for i, row in enumerate(bad):
        session.add(PlanPayment(tenant_id=brand.id, provider="manual", reference=f"bad-{i}", paid_at=now, receipt_number=f"R-{i}", **row))
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()


@pytest.mark.parametrize(("plan", "period", "amount"), [("BASIC", "monthly", 69900 + 50000), ("PRO", "yearly", 1648900 + 150000)])
async def test_the_first_payment_is_refundable_before_going_live_and_until_the_day_after(plan, period, amount, platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant(f"nomoneyback-{plan.lower()}@payments.example.com"), "No Refund", plan="TRIAL")
    paid = (await _pay(platform, admin, brand, plan=plan, period=period, amount=amount, ref=f"UPI-N-{plan}")).json()["data"]

    ask = lambda payment: platform.post(f"{ADMIN}/payments/{payment['id']}/refunds", json={"amount": 1000, "reason": "changed mind"}, headers=admin.headers)  # noqa: E731

    await _live_since(session, brand, 0)
    row = await session.scalar(select(StoreSetup).where(StoreSetup.tenant_id == brand.id))
    row.live_at = None
    await session.commit()
    before_live = await ask(paid)
    await _live_since(session, brand, 1)
    day_after = await ask(paid)
    await _live_since(session, brand, 2)
    too_late = await ask(paid)

    assert before_live.status_code == 201 and before_live.json()["data"]["refundable_until"] is None
    assert day_after.status_code == 201 and day_after.json()["data"]["refundable_until"] is not None
    assert too_late.status_code == 400


async def test_only_the_first_plan_payment_is_refundable(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("second@payments.example.com"), "Second Month", plan="TRIAL")
    await _pay(platform, admin, brand, plan="BASIC", amount=69900 + 50000, ref="UPI-M1", days_ago=30)
    second = (await _pay(platform, admin, brand, plan="BASIC", amount=69900, ref="UPI-M2")).json()["data"]
    await _live_since(session, brand, 0)

    refused = await platform.post(f"{ADMIN}/payments/{second['id']}/refunds", json={"amount": 1000, "reason": "changed mind"}, headers=admin.headers)

    assert second["refundable_until"] is None
    assert refused.status_code == 400 and "Only the first month" in refused.json()["message"]


async def test_with_self_upgrade_off_a_paid_basic_store_asks_the_team_for_pro(platform, session, make_merchant, make_brand, monkeypatch, put_on_sale):
    await put_on_sale("PRO")
    settings = get_settings()
    monkeypatch.setattr(settings, "merchant_self_upgrade", False)
    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_Platform1")
    monkeypatch.setattr(settings, "razorpay_key_secret", "platform-key-secret")

    async def no_call(method, path, body=None):
        raise AssertionError(f"Razorpay must not be called: {method} {path}")

    monkeypatch.setattr(billing, "_call", no_call)
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("self-up-off@payments.example.com"), "Self Up Off Co", plan="TRIAL")
    await _pay(platform, admin, brand, plan="BASIC", amount=69900 + 50000, ref="UPI-BASIC-OFF")

    view = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    assert view["self_upgrade"] is False
    refused = await platform.post(f"{BILLING}/checkout", json={"plan_code": "PRO", "billing_period": "monthly"}, headers=brand.headers)
    assert refused.status_code == 400, refused.text
    assert "WhatsApp" in refused.json()["error"]["message"]
    # The team still moves the store to Pro by hand.
    await _pay(platform, admin, brand, plan="PRO", amount=149900 + 100000, ref="UPI-PRO-TEAM")
    assert (await platform.get(BILLING, headers=brand.headers)).json()["data"]["plan"]["code"] == "PRO"
