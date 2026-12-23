"""Phase 3: extras and moving to Pro. The client approves every new amount; the old automatic payment stops only then."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, update

from app.charges.models import StoreAddon
from app.core.config import get_settings
from app.lifecycle.models import TeamNotification
from app.subscriptions import autopay, extras
from app.subscriptions.constants import Feature, Limit
from app.subscriptions.entitlements import get_entitlements, is_basic
from app.subscriptions.models import BrandSubscription, PlanPayment, SubscriptionCheckout
from app.subscriptions.payments import quote, record_payment
from tests.brands.conftest import open_store
from tests.brands.test_autopay_safety import MONTH, _hook, _sub, rzp  # noqa: F401  (a fixture)
from tests.brands.test_billing import BILLING, _signed

CHANGE = f"{BILLING}/change"
DAY = timedelta(days=1)


async def _store(session, make_merchant, make_brand, *, plan="BASIC", days=30, left=15, amount=69900, period="monthly", autopaid=True, reference="first"):
    """A live store that paid for `days` days, with `left` left."""
    brand = await make_brand(await make_merchant(f"{plan.lower()}{days}{left}@change.example.com"), f"{plan} {days}", plan=plan)
    await open_store(session, brand)
    now = datetime.now(timezone.utc)
    start, end = now - (days - left) * DAY, now + left * DAY
    payment = await record_payment(session, brand.id, plan_code=plan, billing_period=period, amount=amount, paid_at=start, reference=reference, provider="manual",
                                   setup_fee_amount=0, period_start=start, period_end=end)  # fmt: skip
    values = {"setup_fee_paid_at": start}
    if autopaid:
        values |= {"billing_provider": "razorpay", "external_subscription_id": "sub_old"}
        session.add(SubscriptionCheckout(tenant_id=brand.id, plan_code=plan, billing_period=period, razorpay_subscription_id="sub_old", status="LINKED"))
    await session.execute(update(BrandSubscription).where(BrandSubscription.tenant_id == brand.id).values(**values))
    await session.commit()
    assert payment.period_end == end
    return brand


def _old(state):
    state["subs"]["sub_old"] = {"id": "sub_old", "status": "active", "paid_count": 1, "notes": {}, "start_at": None}


async def _preview(platform, brand, expect=200, **body):
    r = await platform.post(f"{CHANGE}/preview", json=body, headers=brand.headers)
    assert r.status_code == expect, r.text
    return r.json()["data"] if expect == 200 else r.json()["message"]


async def _start(platform, brand, **body):
    seen = await _preview(platform, brand, **body)
    r = await platform.post(CHANGE, json={**body, "pay_now": seen["pay_now"], "recurring": seen["recurring"]}, headers=brand.headers)
    assert r.status_code == 200, r.text
    return seen, r.json()["data"]


def _approved(state, sub_id, payment="pay_now", amount=None):
    """Razorpay after the client approves: authenticated, and today's amount on a paid invoice."""
    state["subs"][sub_id]["status"] = "authenticated"
    if amount:
        state["invoices"][sub_id] = [{"status": "paid", "payment_id": payment, "amount_paid": amount, "paid_at": int(time.time())}]


async def _addons(session, brand):
    session.expire_all()
    rows = (await session.scalars(select(StoreAddon).where(StoreAddon.tenant_id == brand.id, StoreAddon.status == "active"))).all()
    return {a.key: (a.quantity, a.next_quantity) for a in rows}


async def _refs(session, brand):
    session.expire_all()
    return {(p.reference, p.kind, p.amount) for p in (await session.scalars(select(PlanPayment).where(PlanPayment.tenant_id == brand.id))).all()}


# ------------------------------------------------------------------- extras


async def test_adding_an_extra(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _store(session, make_merchant, make_brand)
    _old(rzp)
    seen, started = await _start(platform, brand, extras={"customer_accounts": 1})
    assert (seen["pay_now"], seen["recurring"]) == (12400, 69900 + 24900)  # half of ₹249, in whole rupees, today
    sub_id = started["checkout"]["subscription_id"]
    created = next(b for m, p, b in rzp["calls"] if m == "POST" and p == "/subscriptions")
    before = await _sub(session, brand)
    end = before.current_period_end
    assert created["start_at"] == int(before.current_period_end.timestamp()) and created["addons"][0]["item"]["amount"] == 12400
    # Not approved: nothing has changed and nothing is stopped.
    assert before.external_subscription_id == "sub_old" and rzp["subs"]["sub_old"]["status"] == "active" and await _addons(session, brand) == {}

    _approved(rzp, sub_id, amount=12400)
    r = await platform.post(f"{BILLING}/confirm", json=_signed("pay_now", sub_id), headers=brand.headers)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["extras"]["items"][0]["quantity"] == 1 and data["next_payment"]["total"] == 94800 and data["is_basic"] is True
    sub = await _sub(session, brand)
    assert (sub.external_subscription_id, sub.status, sub.current_period_end) == (sub_id, "ACTIVE", end)
    assert rzp["subs"]["sub_old"]["status"] == "cancelled"
    assert ("pay_now", "extra", 12400) in await _refs(session, brand)
    ent = await get_entitlements(session, brand.id)
    assert ent.has(Feature.CUSTOMER_ACCOUNTS) and not ent.has(Feature.TEAM_ROLES) and await is_basic(session, brand.id)

    # The next month is charged once at the new price, and the extra goes on.
    later = int((end + timedelta(minutes=5)).timestamp())
    notes = rzp["subs"][sub_id]["notes"]
    assert await _hook(platform, "subscription.charged", sub_id, payment="pay_2", amount=94800, notes=notes, start=later, created_at=later) == "applied"
    row = await session.scalar(select(StoreAddon).where(StoreAddon.tenant_id == brand.id).execution_options(populate_existing=True))
    assert (row.status, row.price) == ("active", 0) and row.paid_until > end + 20 * DAY
    assert ("pay_2", "plan", 94800) in await _refs(session, brand)


async def test_browser_closed_and_messages_in_any_order(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _store(session, make_merchant, make_brand)
    _old(rzp)
    _, started = await _start(platform, brand, extras={"staff_login": 1})
    sub_id = started["checkout"]["subscription_id"]
    end = (await _sub(session, brand)).current_period_end
    _approved(rzp, sub_id, amount=12400)
    first = rzp["subs"][sub_id]["start_at"]
    notes = rzp["subs"][sub_id]["notes"]
    rzp["down"] = False
    # Razorpay's "activated" for a later first period must not move the period already paid for.
    for event in ("subscription.activated", "subscription.activated"):
        await _hook(platform, event, sub_id, notes=notes, start=first)
    assert abs((await _sub(session, brand)).current_period_end - end) < timedelta(seconds=2)
    assert await _addons(session, brand) == {"staff_login": (1, None)}
    # Today's payment arrives as an ordinary "charged" message, then the browser comes back, then the check runs.
    await _hook(platform, "subscription.charged", sub_id, notes=notes, start=first, payment="pay_now", amount=12400)
    await platform.post(f"{BILLING}/confirm", json=_signed("pay_now", sub_id), headers=brand.headers)
    await autopay.reconcile(session, now=datetime.now(timezone.utc) + timedelta(minutes=11))
    assert [r for r in await _refs(session, brand) if r[0] != "first"] == [("pay_now", "extra", 12400)]
    assert (await get_entitlements(session, brand.id)).limit(Limit.STAFF) == 2


async def test_the_check_records_todays_amount_when_nobody_reported_it(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _store(session, make_merchant, make_brand)
    _old(rzp)
    _, started = await _start(platform, brand, extras={"staff_login": 1})
    sub_id = started["checkout"]["subscription_id"]
    rzp["subs"][sub_id]["status"] = "authenticated"  # approved, but the payment is not listed yet
    r = await platform.post(f"{BILLING}/confirm", json=_signed("pay_now", sub_id), headers=brand.headers)
    assert r.status_code == 200
    _approved(rzp, sub_id, amount=12400)
    later = datetime.now(timezone.utc) + timedelta(minutes=11)
    for n in range(2):
        await autopay.reconcile(session, now=later + n * timedelta(minutes=11))
    assert ("pay_now", "extra", 12400) in await _refs(session, brand) and len(await _refs(session, brand)) == 2


async def test_basic_has_one_extra_and_never_a_pro_one(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _store(session, make_merchant, make_brand)
    for wanted in ({"customer_accounts": 1, "staff_login": 1}, {"staff_login": 2}, {"email_campaigns": 1}, {"product_feed": 1}, {"nonsense": 1}):
        await _preview(platform, brand, expect=400, extras=wanted)
    r = await platform.post(CHANGE, json={"extras": {"staff_login": 1}, "pay_now": 1, "recurring": 1}, headers=brand.headers)
    assert r.status_code == 409  # the browser's price is not used
    offered = (await platform.get(BILLING, headers=brand.headers)).json()["data"]["extras"]
    assert {i["key"] for i in offered["items"]} == {"customer_accounts", "staff_login", "gst_invoices"} and offered["price"] == 24900


async def test_pro_adds_several_and_yearly_pays_the_days_left(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _store(session, make_merchant, make_brand, plan="PRO", days=360, left=90, amount=1649900, period="yearly")
    seen = await _preview(platform, brand, extras={"email_campaigns": 1, "product_feed": 1, "staff_login": 2})
    assert seen["pay_now"] == 62400 * 2 + 124900  # a quarter of ₹2,499 each, rounded down
    assert seen["recurring"] == 1649900 + 4 * 249900


async def test_removing_an_extra_keeps_it_until_it_was_paid_for(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _store(session, make_merchant, make_brand, autopaid=False)
    end = (await _sub(session, brand)).current_period_end
    await extras.add(session, brand.id, "customer_accounts", 1, paid_until=end, paid=12400)
    await session.commit()
    seen, started = await _start(platform, brand, extras={})
    assert (seen["pay_now"], seen["recurring"], started["checkout"]) == (0, 69900, None)
    assert started["billing"]["next_payment"]["total"] == 69900
    assert await _addons(session, brand) == {"customer_accounts": (1, 0)}
    assert (await get_entitlements(session, brand.id)).has(Feature.CUSTOMER_ACCOUNTS)
    await session.execute(update(StoreAddon).where(StoreAddon.tenant_id == brand.id).values(paid_until=datetime.now(timezone.utc) - DAY))
    await session.commit()
    assert not (await get_entitlements(session, brand.id)).has(Feature.CUSTOMER_ACCOUNTS)


async def test_removing_with_automatic_payment_needs_the_lower_amount_approved(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _store(session, make_merchant, make_brand)
    _old(rzp)
    end = (await _sub(session, brand)).current_period_end
    await extras.add(session, brand.id, "customer_accounts", 1, paid_until=end, paid=0)
    await session.commit()
    seen, started = await _start(platform, brand, extras={})
    assert (seen["pay_now"], seen["needs_approval"]) == (0, True)
    assert await _addons(session, brand) == {"customer_accounts": (1, None)}  # still paid for and kept until approved
    sub_id = started["checkout"]["subscription_id"]
    _approved(rzp, sub_id)
    await _hook(platform, "subscription.authenticated", sub_id, notes=rzp["subs"][sub_id]["notes"], status="authenticated")
    # A future first charge is only known from start_at, which this message lacks: the check picks it up.
    await autopay.reconcile(session, now=datetime.now(timezone.utc) + timedelta(minutes=11))
    assert await _addons(session, brand) == {"customer_accounts": (1, 0)}
    assert (await _sub(session, brand)).external_subscription_id == sub_id and rzp["subs"]["sub_old"]["status"] == "cancelled"


async def test_a_payment_that_leaves_an_extra_out_ends_it_and_tells_the_team(session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _store(session, make_merchant, make_brand, autopaid=False)
    end = (await _sub(session, brand)).current_period_end
    await extras.add(session, brand.id, "customer_accounts", 1, paid_until=end, paid=0)
    assert (await quote(session, brand.id, "BASIC", "monthly")).total == 94800
    now = datetime.now(timezone.utc)
    await record_payment(session, brand.id, plan_code="BASIC", billing_period="monthly", amount=94800, paid_at=now, reference="upi-1", provider="manual")
    assert await _addons(session, brand) == {"customer_accounts": (1, None)}
    await record_payment(session, brand.id, plan_code="BASIC", billing_period="monthly", amount=69900, paid_at=now, reference="upi-2", provider="manual")
    assert await _addons(session, brand) == {}
    assert await session.scalar(select(func.count()).where(TeamNotification.dedupe_key == "extra-ended:upi-2")) == 1


async def test_never_two_changes_waiting(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _store(session, make_merchant, make_brand)
    _old(rzp)
    _, one = await _start(platform, brand, extras={"staff_login": 1})
    _, again = await _start(platform, brand, extras={"staff_login": 1})
    assert one["checkout"]["subscription_id"] == again["checkout"]["subscription_id"]
    _, pro = await _start(platform, brand, upgrade="monthly")
    assert rzp["subs"][one["checkout"]["subscription_id"]]["status"] == "cancelled"
    # Approved in an old tab all the same, after the move to Pro: it is stopped, its money is for refund.
    _approved(rzp, pro["checkout"]["subscription_id"], amount=pro["checkout"]["first_charge"])
    await platform.post(f"{BILLING}/confirm", json=_signed("pay_now", pro["checkout"]["subscription_id"]), headers=brand.headers)
    await session.execute(update(SubscriptionCheckout).where(SubscriptionCheckout.razorpay_subscription_id == one["checkout"]["subscription_id"]).values(status="OPEN"))
    await session.commit()
    late = one["checkout"]["subscription_id"]
    _approved(rzp, late, payment="pay_late", amount=12400)
    r = await platform.post(f"{BILLING}/confirm", json=_signed("pay_late", late), headers=brand.headers)
    assert r.status_code == 409 and rzp["subs"][late]["status"] == "cancelled"
    assert await session.scalar(select(func.count()).where(TeamNotification.dedupe_key == "billing:duplicate:pay_late")) == 1
    assert (await _sub(session, brand)).external_subscription_id == pro["checkout"]["subscription_id"]


# ------------------------------------------------------------- moving to Pro


async def test_basic_to_pro_takes_off_the_unused_days(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _store(session, make_merchant, make_brand)
    _old(rzp)
    end = (await _sub(session, brand)).current_period_end
    await extras.add(session, brand.id, "customer_accounts", 1, paid_until=end, paid=0)
    await session.commit()
    seen, started = await _start(platform, brand, upgrade="monthly")
    assert (seen["credit"], seen["pay_now"], seen["recurring"]) == (35000, 149900 - 35000, 149900)  # no setup fee
    assert (await _sub(session, brand)).external_subscription_id == "sub_old"
    sub_id = started["checkout"]["subscription_id"]
    _approved(rzp, sub_id, amount=114900)
    r = await platform.post(f"{BILLING}/confirm", json=_signed("pay_now", sub_id), headers=brand.headers)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert (data["plan"]["code"], data["is_basic"], data["next_payment"]["total"]) == ("PRO", False, 149900)
    assert await _addons(session, brand) == {}  # Pro includes it
    sub = await _sub(session, brand)
    assert sub.status == "ACTIVE" and 27 * DAY < sub.current_period_end - datetime.now(timezone.utc) < 32 * DAY
    assert rzp["subs"]["sub_old"]["status"] == "cancelled"
    payment = await session.scalar(select(PlanPayment).where(PlanPayment.reference == "pay_now"))
    assert (payment.plan_code, payment.amount, payment.setup_fee_amount) == ("PRO", 114900, 0)
    # The cancelled Basic payment's own message changes nothing.
    await _hook(platform, "subscription.cancelled", "sub_old", status="cancelled")
    assert (await _sub(session, brand)).external_subscription_id == sub_id


async def test_unused_days_worth_more_than_pro_become_days_on_pro(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _store(session, make_merchant, make_brand, days=365, left=300, amount=769900, period="yearly")
    seen = await _preview(platform, brand, upgrade="monthly")
    assert seen["credit"] == 632800 and seen["pay_now"] == 0
    free = datetime.fromisoformat(seen["next_at"]) - datetime.now(timezone.utc)
    assert 4.1 * 30 * DAY < free < 4.4 * 31 * DAY
    yearly = await _preview(platform, brand, upgrade="yearly")
    assert yearly["pay_now"] == 1649900 - 632800


async def test_when_a_change_is_refused(platform, session, make_merchant, make_brand, rzp, monkeypatch):  # noqa: F811
    brand = await _store(session, make_merchant, make_brand)

    async def with_values(**values):
        await session.execute(update(BrandSubscription).where(BrandSubscription.tenant_id == brand.id).values(**values))
        await session.commit()
        return await _preview(platform, brand, expect=409, upgrade="monthly")

    assert "pay what is due" in await with_values(status="PAST_DUE")
    assert "Keep my plan" in await with_values(status="ACTIVE", cancel_at_period_end=True)
    await session.execute(update(BrandSubscription).where(BrandSubscription.tenant_id == brand.id).values(cancel_at_period_end=False))
    await session.commit()
    await _preview(platform, brand, expect=400)
    await _preview(platform, brand, expect=400, upgrade="monthly", extras={})
    monkeypatch.setattr(get_settings(), "merchant_self_upgrade", False)
    assert "WhatsApp" in await _preview(platform, brand, expect=400, upgrade="monthly")
    monkeypatch.setattr(get_settings(), "feature_paid_extras", False)
    await _preview(platform, brand, expect=403, extras={"staff_login": 1})
    assert (await platform.get(BILLING, headers=brand.headers)).json()["data"]["extras"] is None


async def test_cancelling_before_the_new_payment_has_charged(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    """There is no cycle to end at Razorpay yet: it is stopped now, and the store stays open for the time paid."""
    brand = await _store(session, make_merchant, make_brand)
    rzp["subs"]["sub_old"] = {"id": "sub_old", "status": "authenticated", "notes": {}, "start_at": int(time.time()) + MONTH}
    r = await platform.post(f"{BILLING}/cancel", headers=brand.headers)
    assert r.status_code == 200, r.text
    await _hook(platform, "subscription.cancelled", "sub_old", status="cancelled")
    sub = await _sub(session, brand)
    assert (sub.status, sub.cancel_at_period_end, sub.external_subscription_id) == ("ACTIVE", True, None)
    assert sub.current_period_end > datetime.now(timezone.utc) + 14 * DAY and rzp["subs"]["sub_old"]["status"] == "cancelled"


@pytest.mark.parametrize("plan", ["BASIC", "PRO"])
async def test_a_store_without_extras_pays_as_before(session, make_merchant, make_brand, plan):
    brand = await _store(session, make_merchant, make_brand, plan=plan, amount=69900 if plan == "BASIC" else 149900)
    q = await quote(session, brand.id, plan, "monthly")
    assert (q.total, q.extras) == (69900 if plan == "BASIC" else 149900, 0)
