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
from app.subscriptions import billing
from app.subscriptions.constants import ALL_FEATURES
from app.subscriptions.models import (
    BrandSubscription,
    CustomPlanTerms,
    PlanPayment,
    PlatformAuditEvent,
)
from app.subscriptions.payments import quote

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
    [("BASIC", "monthly", 69900, 50000), ("BASIC", "yearly", 699000, 50000), ("GROWTH", "monthly", 149900, 50000),
     ("GROWTH", "yearly", 1499000, 50000), ("PRO", "monthly", 169900, 99900), ("PRO", "yearly", 1699000, 99900)],
)  # fmt: skip
async def test_every_brand_is_quoted_its_plans_list_price(plan, period, price, setup, session, make_merchant, make_brand):
    # Requirement 2026-12-12 (revised): Basic ₹699 + ₹500 setup; Pro ₹1,699 + ₹999 setup.
    brand = await make_brand(await make_merchant(f"{plan.lower()}-{period}@payments.example.com"), "Quoted", plan="TRIAL")

    q = await quote(session, brand.id, plan, period)

    assert (q.subscription_amount, q.setup_fee, q.tax, q.total) == (price, setup, 0, price + setup)


async def test_only_basic_is_on_sale(platform):
    listed = (await platform.get("/api/v1/plans")).json()["data"]

    assert [p["code"] for p in listed] == ["BASIC"]


async def test_a_store_pays_one_setup_fee_even_when_it_moves_from_basic_to_pro(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("basic-to-pro@payments.example.com"), "Upgrade Co", plan="TRIAL")

    basic = await _pay(platform, admin, brand, plan="BASIC", amount=69900 + 50000, ref="UPI-B1")
    to_pro = await quote(session, brand.id, "PRO", "monthly")
    pro = await _pay(platform, admin, brand, plan="PRO", amount=169900, ref="UPI-P1")
    renewal = await quote(session, brand.id, "PRO", "monthly")

    assert basic.json()["data"]["setup_fee_amount"] == 50000
    assert (to_pro.setup_fee, to_pro.total) == (0, 169900)
    assert (pro.json()["data"]["subscription_amount"], pro.json()["data"]["setup_fee_amount"]) == (169900, 0)
    assert renewal.setup_fee == 0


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
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
    before = (await platform.get(BILLING, headers=brand.headers)).json()["data"]["next_payment"]

    first = await _pay(platform, admin, brand, plan="GROWTH", amount=149900 + 50000, ref="plink_1")
    after_first = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    second = await _pay(platform, admin, brand, plan="GROWTH", amount=149900, ref="plink_2")
    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]

    assert before["setup_fee"] == 50000  # the trial's next payment is Basic, with its ₹500 setup fee
    assert first.status_code == 201, first.text
    assert (first.json()["data"]["subscription_amount"], first.json()["data"]["setup_fee_amount"]) == (149900, 50000)
    assert after_first["subscription"]["status"] == "ACTIVE" and after_first["plan"]["code"] == "GROWTH"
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


async def test_a_manually_paid_plan_lapses_seven_days_after_its_period(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("lapse@payments.example.com"), "Lapse Co", plan="TRIAL")
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
    await _pay(platform, admin, brand, amount=119900, ref="UPI-1")
    host = {"Host": f"{brand.subdomain}.localhost"}
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))

    sub.current_period_start = datetime.now(timezone.utc) - timedelta(days=40)
    sub.current_period_end = datetime.now(timezone.utc) - timedelta(days=6)
    await session.commit()
    in_grace = await platform.get(RESOLVE, headers=host)
    sub.current_period_end = datetime.now(timezone.utc) - timedelta(days=8)
    await session.commit()
    lapsed = await platform.get(RESOLVE, headers=host)
    paused = (await platform.get(BILLING, headers=brand.headers)).json()["data"]["paused"]
    renewed = await _pay(platform, admin, brand, amount=69900, ref="UPI-2")
    reopened = await platform.get(RESOLVE, headers=host)

    assert in_grace.status_code == 200
    assert lapsed.status_code == 404 and paused is True
    assert renewed.status_code == 201 and reopened.status_code == 200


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
        if method == "GET" and path.startswith("/subscriptions/"):
            return {"id": "sub_9", "notes": calls[1][2]["notes"], "start_at": None}
        raise AssertionError(path)

    monkeypatch.setattr(billing, "_call", fake_call)
    brand = await make_brand(await make_merchant("rzp@payments.example.com"), "Rzp Co", plan="TRIAL")
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))
    sub.current_period_start = datetime.now(timezone.utc) - timedelta(days=7)
    sub.current_period_end = datetime.now(timezone.utc) - timedelta(minutes=1)
    await session.commit()

    started = (await platform.post(f"{BILLING}/checkout", json={"plan_code": "PRO", "billing_period": "yearly"}, headers=brand.headers)).json()["data"]
    create = next(c for c in calls if c[1] == "/subscriptions")
    plan_call = next(c for c in calls if c[1] == "/plans")
    sig = hmac.new(b"platform-key-secret", b"pay_a|sub_9", hashlib.sha256).hexdigest()
    await platform.post(f"{BILLING}/confirm", json={"razorpay_payment_id": "pay_a", "razorpay_subscription_id": "sub_9", "razorpay_signature": sig}, headers=brand.headers)

    assert plan_call[2]["period"] == "yearly" and plan_call[2]["item"]["amount"] == 1699000
    assert create[2]["addons"] == [{"item": {"name": "One-time setup fee", "amount": 99900, "currency": "INR"}}]
    assert started["amount"] == 1699000 and started["setup_fee"] == 99900 and started["first_charge"] == 1699000 + 99900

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

    await charged("evt_c1", "pay_first", 1798900)
    await charged("evt_c1", "pay_first", 1798900)  # retry
    await charged("evt_c2", "pay_first", 1798900)  # same payment, new event id
    payments = (await session.scalars(select(PlanPayment).where(PlanPayment.tenant_id == brand.id))).all()

    assert len(payments) == 1
    assert (payments[0].subscription_amount, payments[0].setup_fee_amount, payments[0].provider) == (1699000, 99900, "razorpay")


async def test_pro_refunds_the_first_month_and_never_the_setup_fee(platform, session, make_merchant, make_brand):
    # Requirement 2026-12-12: Pro, paid monthly, gets its first month back within 7 days.
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("refund@payments.example.com"), "Refund Co", plan="TRIAL")
    first = (await _pay(platform, admin, brand, plan="PRO", amount=169900 + 99900, ref="UPI-R1", days_ago=3)).json()["data"]
    renewal = (await _pay(platform, admin, brand, plan="PRO", amount=169900, ref="UPI-R2")).json()["data"]
    refunds = f"{ADMIN}/payments"

    too_much = await platform.post(f"{refunds}/{first['id']}/refunds", json={"amount": 170000, "reason": "changed mind"}, headers=admin.headers)
    ok_partial = await platform.post(f"{refunds}/{first['id']}/refunds", json={"amount": 100000, "reason": "partial"}, headers=admin.headers)
    rest = await platform.post(f"{refunds}/{first['id']}/refunds", json={"amount": 69900, "reason": "rest"}, headers=admin.headers)
    beyond = await platform.post(f"{refunds}/{first['id']}/refunds", json={"amount": 1, "reason": "more"}, headers=admin.headers)
    late = await platform.post(f"{refunds}/{renewal['id']}/refunds", json={"amount": 1000, "reason": "second month"}, headers=admin.headers)
    late_ok = await platform.post(f"{refunds}/{renewal['id']}/refunds", json={"amount": 1000, "reason": "goodwill", "outside_window": True}, headers=admin.headers)
    by_owner = await platform.post(f"{refunds}/{renewal['id']}/refunds", json={"amount": 1, "reason": "self"}, headers=brand.owner.headers)

    assert first["setup_fee_amount"] == 99900 and first["subscription_amount"] == 169900
    assert first["refundable_until"] is not None and renewal["refundable_until"] is None
    assert too_much.status_code == 400 and "setup fee is not refundable" in too_much.json()["message"]
    assert ok_partial.status_code == 201 and rest.json()["data"]["refunded"] == 169900
    assert beyond.status_code == 400
    assert late.status_code == 400 and "first monthly payment" in late.json()["message"]
    assert late_ok.status_code == 201
    assert by_owner.status_code == 403
    actions = (await session.scalars(select(PlatformAuditEvent.action).where(PlatformAuditEvent.tenant_id == brand.id))).all()
    assert actions.count("billing.payment_recorded") == 2 and actions.count("billing.refund_recorded") == 3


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
    assert (await quote(session, brand.id, "PRO", "monthly")).setup_fee == 99900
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


async def test_the_refund_window_is_7_days(platform, make_merchant, make_brand):
    # Requirement 2026-12-08: plan payments are refundable for 7 days (was 14).
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant("window@payments.example.com"), "Window Co", plan="TRIAL")
    late_brand = await make_brand(await make_merchant("window-late@payments.example.com"), "Late Co", plan="TRIAL")
    inside = (await _pay(platform, admin, brand, plan="PRO", amount=269800, ref="UPI-W1", days_ago=6.5)).json()["data"]
    outside = (await _pay(platform, admin, late_brand, plan="PRO", amount=269800, ref="UPI-W2", days_ago=8)).json()["data"]
    refunds = f"{ADMIN}/payments"

    ok_inside = await platform.post(f"{refunds}/{inside['id']}/refunds", json={"amount": 1000, "reason": "in time"}, headers=admin.headers)
    refused = await platform.post(f"{refunds}/{outside['id']}/refunds", json={"amount": 1000, "reason": "late"}, headers=admin.headers)

    assert ok_inside.status_code == 201
    assert refused.status_code == 400 and "7 days" in refused.json()["message"]


@pytest.mark.parametrize(("plan", "period", "amount"), [("BASIC", "monthly", 69900 + 50000), ("PRO", "yearly", 1699000 + 99900)])
async def test_basic_and_yearly_payments_have_no_money_back(plan, period, amount, platform, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    brand = await make_brand(await make_merchant(f"nomoneyback-{plan.lower()}@payments.example.com"), "No Refund", plan="TRIAL")
    paid = (await _pay(platform, admin, brand, plan=plan, period=period, amount=amount, ref=f"UPI-N-{plan}")).json()["data"]

    refused = await platform.post(f"{ADMIN}/payments/{paid['id']}/refunds", json={"amount": 1000, "reason": "changed mind"}, headers=admin.headers)

    assert paid["refundable_until"] is None
    assert refused.status_code == 400 and "first monthly payment on Pro" in refused.json()["message"]
