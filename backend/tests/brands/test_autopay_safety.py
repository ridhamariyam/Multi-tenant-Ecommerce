"""An automatic payment is never lost: Razorpay's signed message (or the 10-minute check) records it and
reopens the store even when the browser closed, once only, in any order; anything unmatched reaches the team."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, update

from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableError
from app.lifecycle.models import TeamNotification
from app.notifications.models import OutboxEmail
from app.subscriptions import autopay, billing
from app.subscriptions.models import BrandSubscription, PlanPayment, SubscriptionCheckout
from tests.brands.conftest import open_store
from tests.brands.test_billing import BILLING, KEY_SECRET, RESOLVE, WEBHOOK_SECRET, _signed, at

HOOK = "/api/v1/billing/razorpay/webhook"
MONTH = 31 * 86400


@pytest.fixture
def rzp(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_Platform1")
    monkeypatch.setattr(settings, "razorpay_key_secret", KEY_SECRET)
    monkeypatch.setattr(settings, "razorpay_billing_webhook_secret", WEBHOOK_SECRET)
    monkeypatch.setattr(settings, "email_from_address", "team@ecommee.example")
    state = {"subs": {}, "invoices": {}, "calls": [], "down": False}

    async def fake_call(method, path, body=None):
        state["calls"].append((method, path, body))
        if state["down"]:
            raise ServiceUnavailableError("Razorpay is unreachable")
        if path == "/plans":
            return {"id": f"plan_{body['notes']['plan_code']}"}
        if method == "POST" and path == "/subscriptions":
            sub_id = f"sub_{uuid.uuid4().hex[:12]}"
            state["subs"][sub_id] = {"id": sub_id, "status": "created", "paid_count": 0, "notes": body["notes"],
                                     "start_at": body.get("start_at"), "plan_id": body["plan_id"], "created_at": int(time.time())}
            return state["subs"][sub_id]
        if path.endswith("/cancel"):
            if state.get("no_cancel"):
                raise ServiceUnavailableError("cannot cancel")
            state["subs"][path.split("/")[2]]["status"] = "cancelled"
            return {"status": "cancelled"}
        if method == "GET" and path.startswith("/subscriptions?"):
            return {"items": list(state["subs"].values())}
        if method == "GET" and path.startswith("/invoices?subscription_id="):
            return {"items": state["invoices"].get(path.split("=")[1].split("&")[0], [])}
        if method == "GET" and path.startswith("/subscriptions/"):
            return state["subs"][path.split("/")[2]]
        raise AssertionError(path)

    monkeypatch.setattr(billing, "_call", fake_call)
    return state


async def _hook(platform, event, sub_id, *, event_id=None, created_at=None, payment=None, amount=69900, notes=None, status="active", start=None, expect=200):
    now = int(time.time())
    start = start or now
    entity = {"id": sub_id, "status": status, "current_start": start, "current_end": start + MONTH, "notes": notes or {}}
    payload = {"subscription": {"entity": entity}}
    if payment:
        payload["payment"] = {"entity": {"id": payment, "amount": amount, "currency": "INR", "status": "captured", "created_at": now}}
    body = json.dumps({"event": event, "created_at": created_at or now, "payload": payload}).encode()
    r = await platform.post(HOOK, content=body, headers={
        "Content-Type": "application/json", "X-Razorpay-Event-Id": event_id or uuid.uuid4().hex,
        "X-Razorpay-Signature": hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()})
    assert r.status_code == expect, r.text
    return r.json()["data"]["result"] if expect == 200 else None


async def _late_store(platform, session, make_merchant, make_brand, email):
    """A store that was open, then not paid for: paused, with a payment window opened but never confirmed."""
    brand = await make_brand(await make_merchant(email), email.split("@")[0], plan="BASIC")
    await open_store(session, brand)
    now = datetime.now(timezone.utc)
    await session.execute(update(BrandSubscription).where(BrandSubscription.tenant_id == brand.id).values(
        status="CANCELLED", billing_provider="manual", setup_fee_paid_at=now - timedelta(days=60),
        current_period_start=now - timedelta(days=40), current_period_end=now - timedelta(days=9)))
    await session.commit()
    assert (await platform.get(RESOLVE, headers=at(brand))).status_code == 404
    started = await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)
    assert started.status_code == 200, started.text
    return brand, started.json()["data"]["subscription_id"]


async def _payments(session, brand):
    return (await session.scalars(select(PlanPayment).where(PlanPayment.tenant_id == brand.id, PlanPayment.kind == "plan"))).all()


async def _sub(session, brand):
    return await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id).execution_options(populate_existing=True))


async def _alerts(session, text):
    inbox = await session.scalar(select(func.count()).select_from(TeamNotification).where(TeamNotification.dedupe_key.contains(text)))
    mail = await session.scalar(select(func.count()).select_from(OutboxEmail).where(OutboxEmail.kind == "billing-alert-team", OutboxEmail.dedupe_key.contains(text)))
    return inbox, mail


async def test_a_charge_reopens_the_store_when_the_browser_was_closed(platform, session, make_merchant, make_brand, rzp):
    brand, sub_id = await _late_store(platform, session, make_merchant, make_brand, "closed@auto.example.com")

    assert await _hook(platform, "subscription.charged", sub_id, payment="pay_closed", notes=rzp["subs"][sub_id]["notes"]) == "applied"

    sub = await _sub(session, brand)
    assert (sub.status, sub.billing_provider, sub.external_subscription_id) == ("ACTIVE", "razorpay", sub_id)
    [payment] = await _payments(session, brand)
    assert (payment.reference, payment.amount, payment.setup_fee_amount) == ("pay_closed", 69900, 0)
    assert (await platform.get(RESOLVE, headers=at(brand))).status_code == 200
    assert (await platform.get(BILLING, headers=brand.headers)).json()["data"]["paused"] is False


async def test_repeats_and_any_order_record_one_payment(platform, session, make_merchant, make_brand, rzp):
    brand, sub_id = await _late_store(platform, session, make_merchant, make_brand, "order@auto.example.com")
    notes, t = rzp["subs"][sub_id]["notes"], int(time.time())

    # The newer message arrives first; the charge is older. The charge must still be recorded.
    assert await _hook(platform, "subscription.activated", sub_id, created_at=t + 5, notes=notes) == "applied"
    await _hook(platform, "subscription.charged", sub_id, event_id="evt_same", created_at=t, payment="pay_order", notes=notes)
    assert await _hook(platform, "subscription.charged", sub_id, event_id="evt_same", created_at=t, payment="pay_order", notes=notes) == "duplicate"
    await _hook(platform, "subscription.charged", sub_id, created_at=t + 9, payment="pay_order", notes=notes)  # new event, same payment
    await _hook(platform, "subscription.authenticated", sub_id, created_at=t - 5, notes=notes, status="authenticated")
    before = await _sub(session, brand)
    end = before.current_period_end
    # The browser comes back at last: nothing restarts.
    back = await platform.post(f"{BILLING}/confirm", json=_signed("pay_order", sub_id), headers=brand.headers)
    assert back.status_code == 200, back.text

    assert [p.reference for p in await _payments(session, brand)] == ["pay_order"]
    after = await _sub(session, brand)
    assert after.status == "ACTIVE" and after.current_period_end == end


async def test_a_payment_window_from_before_this_change_is_matched_by_its_notes(platform, session, make_merchant, make_brand, rzp):
    brand, sub_id = await _late_store(platform, session, make_merchant, make_brand, "older@auto.example.com")
    await session.execute(SubscriptionCheckout.__table__.delete().where(SubscriptionCheckout.razorpay_subscription_id == sub_id))
    await session.commit()

    assert await _hook(platform, "subscription.charged", sub_id, payment="pay_older", notes=rzp["subs"][sub_id]["notes"]) == "applied"
    assert (await _sub(session, brand)).external_subscription_id == sub_id


async def test_the_regular_check_finds_a_payment_no_message_reported(platform, session, make_merchant, make_brand, rzp):
    brand, sub_id = await _late_store(platform, session, make_merchant, make_brand, "silent@auto.example.com")
    now = int(time.time())
    rzp["subs"][sub_id].update(status="active", paid_count=1, current_start=now, current_end=now + MONTH)
    rzp["invoices"][sub_id] = [{"id": "inv_1", "status": "paid", "payment_id": "pay_silent", "amount_paid": 69900, "paid_at": now,
                                "billing_start": now, "billing_end": now + MONTH}]
    later = datetime.now(timezone.utc) + timedelta(minutes=11)

    first = await autopay.reconcile(session, now=later)
    again = await autopay.reconcile(session, now=later + timedelta(minutes=11))

    assert first["applied"] == 1 and again["applied"] == 0
    assert [p.reference for p in await _payments(session, brand)] == ["pay_silent"]
    assert (await platform.get(RESOLVE, headers=at(brand))).status_code == 200


async def test_the_check_finds_a_missed_renewal_of_a_linked_store(platform, session, make_merchant, make_brand, rzp):
    brand, sub_id = await _late_store(platform, session, make_merchant, make_brand, "renewal@auto.example.com")
    start = int(time.time()) - MONTH - 7200
    notes = rzp["subs"][sub_id]["notes"]
    await _hook(platform, "subscription.charged", sub_id, payment="pay_r1", notes=notes, start=start)
    end = start + MONTH
    rzp["subs"][sub_id].update(status="active", paid_count=2, current_start=end, current_end=end + MONTH)
    rzp["invoices"][sub_id] = [
        {"id": "inv_1", "status": "paid", "payment_id": "pay_r1", "amount_paid": 69900, "paid_at": start, "billing_start": start, "billing_end": end},
        {"id": "inv_2", "status": "paid", "payment_id": "pay_r2", "amount_paid": 69900, "paid_at": end, "billing_start": end, "billing_end": end + MONTH},
    ]

    await autopay.reconcile(session, now=datetime.now(timezone.utc) + timedelta(minutes=11))

    assert sorted(p.reference for p in await _payments(session, brand)) == ["pay_r1", "pay_r2"]
    assert int((await _sub(session, brand)).current_period_end.timestamp()) == end + MONTH


async def test_an_unpaid_window_changes_nothing_and_stops_being_watched_when_it_expires(platform, session, make_merchant, make_brand, rzp):
    brand, sub_id = await _late_store(platform, session, make_merchant, make_brand, "unpaid@auto.example.com")
    later = datetime.now(timezone.utc) + timedelta(minutes=11)
    await autopay.reconcile(session, now=later)
    assert (await _sub(session, brand)).status == "CANCELLED" and await _payments(session, brand) == []

    rzp["subs"][sub_id]["status"] = "expired"
    await autopay.reconcile(session, now=later + timedelta(minutes=11))
    row = await session.scalar(select(SubscriptionCheckout).where(SubscriptionCheckout.razorpay_subscription_id == sub_id).execution_options(populate_existing=True))
    assert row.status == "CLOSED"


async def test_razorpay_being_down_loses_nothing(platform, session, make_merchant, make_brand, rzp):
    brand, sub_id = await _late_store(platform, session, make_merchant, make_brand, "down@auto.example.com")
    rzp["down"] = True
    later = datetime.now(timezone.utc) + timedelta(minutes=11)
    assert (await autopay.reconcile(session, now=later))["applied"] == 0
    row = await session.scalar(select(SubscriptionCheckout).where(SubscriptionCheckout.razorpay_subscription_id == sub_id).execution_options(populate_existing=True))
    assert row.status == "OPEN"


async def test_ecommee_money_that_cannot_be_matched_reaches_the_team_once(platform, session, rzp):
    ghost = {"tenant_id": str(uuid.uuid4()), "plan_code": "BASIC", "billing_period": "monthly"}
    for _ in range(2):
        assert await _hook(platform, "subscription.charged", "sub_ghost", payment="pay_ghost", notes=ghost) == "rejected"
    assert await _alerts(session, "pay_ghost") == (1, 1)


async def test_another_apps_payment_on_the_shared_account_is_ignored_quietly(platform, session, rzp):
    assert await _hook(platform, "subscription.charged", "sub_other", payment="pay_other", notes={"resort_id": "7", "plan_id": "x"}) == "ignored"
    assert await _hook(platform, "subscription.charged", "sub_other2", payment="pay_other2", notes={"tenant_id": "shop-7"}) == "ignored"
    assert await _alerts(session, "pay_other") == (0, 0)


async def test_two_windows_both_paid_keep_one_and_tell_the_team_to_refund(platform, session, make_merchant, make_brand, rzp):
    brand, first = await _late_store(platform, session, make_merchant, make_brand, "twice@auto.example.com")
    second = "sub_from_before"  # made by the previous version, which did not reuse or cancel unpaid ones
    rzp["subs"][second] = {**rzp["subs"][first], "id": second}

    await _hook(platform, "subscription.charged", first, payment="pay_a", notes=rzp["subs"][first]["notes"])
    await _hook(platform, "subscription.charged", second, payment="pay_b", notes=rzp["subs"][second]["notes"])

    assert (await _sub(session, brand)).external_subscription_id == first
    assert [p.reference for p in await _payments(session, brand)] == ["pay_a"]
    assert rzp["subs"][second]["status"] == "cancelled"  # never charged again
    assert await _alerts(session, "pay_b") == (1, 1)


async def test_money_after_the_plan_ended_is_recorded_and_the_team_told(platform, session, make_merchant, make_brand, rzp):
    brand, sub_id = await _late_store(platform, session, make_merchant, make_brand, "ended@auto.example.com")
    notes, t = rzp["subs"][sub_id]["notes"], int(time.time())
    await _hook(platform, "subscription.activated", sub_id, created_at=t, notes=notes)
    await _hook(platform, "subscription.cancelled", sub_id, created_at=t + 60, notes=notes, status="cancelled")
    await _hook(platform, "subscription.charged", sub_id, created_at=t - 60, payment="pay_late", notes=notes)

    assert (await _sub(session, brand)).status == "CANCELLED"  # a late message does not undo the cancellation
    assert [p.reference for p in await _payments(session, brand)] == ["pay_late"]
    assert await _alerts(session, "pay_late") == (1, 1)


async def test_a_forged_message_does_nothing(platform, session, make_merchant, make_brand, rzp):
    brand, sub_id = await _late_store(platform, session, make_merchant, make_brand, "forged@auto.example.com")
    r = await platform.post(HOOK, content=b'{"event":"subscription.charged"}', headers={"X-Razorpay-Signature": "bad"})
    assert r.status_code == 401
    assert (await _sub(session, brand)).status == "CANCELLED"


async def _click_pay(platform, brand, plan="BASIC"):
    return await platform.post(f"{BILLING}/checkout", json={"plan_code": plan}, headers=brand.headers)


async def test_paying_again_uses_the_same_unpaid_window(platform, session, make_merchant, make_brand, rzp):
    brand, first = await _late_store(platform, session, make_merchant, make_brand, "again@auto.example.com")
    assert (await _click_pay(platform, brand)).json()["data"]["subscription_id"] == first
    assert len(rzp["subs"]) == 1


async def test_an_older_unpaid_one_is_cancelled_before_a_new_one_is_made(platform, session, make_merchant, make_brand, rzp):
    """Made by the previous version: known only from Razorpay's list."""
    brand, first = await _late_store(platform, session, make_merchant, make_brand, "older2@auto.example.com")
    await session.execute(SubscriptionCheckout.__table__.delete().where(SubscriptionCheckout.razorpay_subscription_id == first))
    await session.commit()
    second = (await _click_pay(platform, brand)).json()["data"]["subscription_id"]
    assert second != first
    assert rzp["subs"][first]["status"] == "cancelled" and rzp["subs"][second]["status"] == "created"


async def test_a_paid_one_nobody_reported_is_applied_instead_of_charging_again(platform, session, make_merchant, make_brand, rzp):
    brand, sub_id = await _late_store(platform, session, make_merchant, make_brand, "already@auto.example.com")
    now = int(time.time())
    rzp["subs"][sub_id].update(status="active", paid_count=1, current_start=now, current_end=now + MONTH)
    rzp["invoices"][sub_id] = [{"id": "inv_1", "status": "paid", "payment_id": "pay_already", "amount_paid": 69900, "paid_at": now, "billing_start": now, "billing_end": now + MONTH}]
    r = await _click_pay(platform, brand)
    assert r.status_code == 409 and "already gone through" in r.text
    assert [p.reference for p in await _payments(session, brand)] == ["pay_already"]
    assert (await platform.get(RESOLVE, headers=at(brand))).status_code == 200 and len(rzp["subs"]) == 1


async def test_a_second_one_that_could_not_be_stopped_is_tried_again_and_reported(platform, session, make_merchant, make_brand, rzp):
    brand, first = await _late_store(platform, session, make_merchant, make_brand, "stubborn@auto.example.com")
    second = "sub_stubborn"
    rzp["subs"][second] = {**rzp["subs"][first], "id": second, "status": "active"}
    rzp["no_cancel"] = True
    await _hook(platform, "subscription.charged", first, payment="pay_s1", notes=rzp["subs"][first]["notes"])
    await _hook(platform, "subscription.charged", second, payment="pay_s2", notes=rzp["subs"][second]["notes"])
    later = datetime.now(timezone.utc) + timedelta(minutes=11)
    await autopay.reconcile(session, now=later)
    assert rzp["subs"][second]["status"] == "active" and await _alerts(session, "stop:sub_stubborn") == (1, 1)

    rzp["no_cancel"] = False
    await autopay.reconcile(session, now=later + timedelta(minutes=11))
    assert rzp["subs"][second]["status"] == "cancelled" and rzp["subs"][first]["status"] != "cancelled"
    assert (await _sub(session, brand)).external_subscription_id == first


# ------------------------------------------------- a failed renewal, then paying again


async def _failed_store(platform, session, make_merchant, make_brand, rzp, email, state):
    """An open store on automatic payment whose renewal failed: Razorpay is retrying (pending) or gave up (halted)."""
    brand, sub_id = await _late_store(platform, session, make_merchant, make_brand, email)
    notes, t = rzp["subs"][sub_id]["notes"], int(time.time())
    await _hook(platform, "subscription.charged", sub_id, created_at=t - 60, payment=f"pay_1_{sub_id}", notes=notes, start=t - MONTH - 60)
    rzp["subs"][sub_id].update(status=state, paid_count=1)
    await _hook(platform, "subscription.pending", sub_id, created_at=t - 30, notes=notes, status="pending", start=t - MONTH - 60)
    if state == "halted":
        await _hook(platform, "subscription.halted", sub_id, created_at=t, notes=notes, status="halted", start=t - MONTH - 60)
    return brand, sub_id


async def _due(platform, brand):
    return (await platform.get(BILLING, headers=brand.headers)).json()["data"]["payment_due"]


async def test_no_second_payment_while_razorpay_is_still_retrying(platform, session, make_merchant, make_brand, rzp):
    brand, old = await _failed_store(platform, session, make_merchant, make_brand, rzp, "retry@auto.example.com", "pending")
    assert (await _due(platform, brand))["kind"] == "autopay_failed"

    refused = await _click_pay(platform, brand)

    assert refused.status_code == 409 and "still trying" in refused.json()["message"]
    assert len(rzp["subs"]) == 1 and rzp["subs"][old]["status"] == "pending"
    assert (await _sub(session, brand)).external_subscription_id == old


async def test_once_razorpay_gives_up_the_client_pays_once(platform, session, make_merchant, make_brand, rzp):
    brand, old = await _failed_store(platform, session, make_merchant, make_brand, rzp, "gaveup@auto.example.com", "halted")
    before = await _due(platform, brand)
    assert before["kind"] == "autopay_stopped" and before["pauses_at"]

    first = await _click_pay(platform, brand)
    second = await _click_pay(platform, brand)  # clicked twice
    assert first.status_code == 200, first.text
    new = first.json()["data"]["subscription_id"]
    assert second.json()["data"]["subscription_id"] == new and first.json()["data"]["first_charge"] == 69900
    # The old one is cancelled before the new one exists, so there is never a moment with two that can charge.
    paths = [(c[0], c[1]) for c in rzp["calls"]]
    assert paths.index(("POST", f"/subscriptions/{old}/cancel")) < max(i for i, c in enumerate(paths) if c == ("POST", "/subscriptions"))
    assert rzp["subs"][old]["status"] == "cancelled"

    # Razorpay's message about that cancellation does not close the store, and the pause date has not moved.
    await _hook(platform, "subscription.cancelled", old, notes=rzp["subs"][old]["notes"], status="cancelled")
    assert await _due(platform, brand) == before
    assert (await platform.get(RESOLVE, headers=at(brand))).status_code == 200

    await _hook(platform, "subscription.charged", new, payment="pay_2", notes=rzp["subs"][new]["notes"])
    assert await _due(platform, brand) is None
    assert (await _sub(session, brand)).status == "ACTIVE" and len(await _payments(session, brand)) == 2
    assert [s for s in rzp["subs"].values() if s["status"] not in ("cancelled", "created")] == []


async def test_if_the_old_one_cannot_be_cancelled_no_new_one_is_offered(platform, session, make_merchant, make_brand, rzp):
    brand, old = await _failed_store(platform, session, make_merchant, make_brand, rzp, "stuck@auto.example.com", "halted")
    rzp["no_cancel"] = True

    refused = await _click_pay(platform, brand)

    assert refused.status_code == 503 and len(rzp["subs"]) == 1
    sub = await _sub(session, brand)
    assert (sub.external_subscription_id, sub.billing_provider, sub.status) == (old, "razorpay", "PAST_DUE")


async def test_a_payment_that_went_through_meanwhile_is_recorded_not_repeated(platform, session, make_merchant, make_brand, rzp):
    brand, old = await _failed_store(platform, session, make_merchant, make_brand, rzp, "meanwhile@auto.example.com", "halted")
    now = int(time.time())
    rzp["subs"][old].update(status="active", paid_count=2, current_start=now, current_end=now + MONTH)
    rzp["invoices"][old] = [{"id": "inv_2", "status": "paid", "payment_id": "pay_card_updated", "amount_paid": 69900, "paid_at": now,
                             "billing_start": now, "billing_end": now + MONTH}]

    refused = await _click_pay(platform, brand)

    assert refused.status_code == 409 and "already gone through" in refused.json()["message"]
    assert len(rzp["subs"]) == 1 and "pay_card_updated" in [p.reference for p in await _payments(session, brand)]
    assert (await _sub(session, brand)).status == "ACTIVE" and await _due(platform, brand) is None


async def test_the_regular_check_notices_razorpay_gave_up(platform, session, make_merchant, make_brand, rzp):
    brand, old = await _failed_store(platform, session, make_merchant, make_brand, rzp, "quiet@auto.example.com", "pending")
    now = int(time.time())
    rzp["subs"][old]["status"] = "halted"  # and its message never reached us
    rzp["invoices"][old] = [{"id": "inv_1", "status": "paid", "payment_id": f"pay_1_{old}", "amount_paid": 69900, "paid_at": now - MONTH,
                             "billing_start": now - MONTH, "billing_end": now}]

    await autopay.reconcile(session, now=datetime.now(timezone.utc) + timedelta(hours=3))

    assert (await _due(platform, brand))["kind"] == "autopay_stopped"
