"""Phase 1A (22 Dec 2026): preview before launch, one Make live action, the review email,
the paid period from the live date (Razorpay autopay included), pausing late hand-billed
stores behind a switch, stores that never pause by themselves, and shopper order emails."""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.lifecycle.models import StoreSetup, TeamNotification
from app.lifecycle.service import missed_payment_notices
from app.notifications.client_notices import queue_account_notices
from app.notifications.models import EmailStatus, OutboxEmail
from app.onboarding.models import StoreApplication
from app.stores.models import Store
from app.subscriptions.models import BrandSubscription, PlanPayment
from app.subscriptions.service import add_period, lapsed
from tests.brands.test_launch_readiness import BILLING, FEE, KEY_SECRET, _pay, _signed, _webhook, rzp  # noqa: F401
from tests.brands.test_publish_guard import _signed_up

ADMIN = "/api/v1/platform/admin"
RESOLVE = "/api/v1/storefront/resolve"
UTC = timezone.utc


async def _one(session, model, brand):
    return await session.scalar(select(model).where(model.tenant_id == brand.id).execution_options(populate_existing=True))


async def _mails(session, kind):
    return list((await session.scalars(select(OutboxEmail).where(OutboxEmail.kind == kind).order_by(OutboxEmail.created_at))).all())


async def _paid_sign_up(platform, session, make_merchant, make_brand, rzp, email, *, plan="BASIC", period="monthly", days_ago=7):  # noqa: F811
    """Signed up on ecommee.online, paid setup + first period online `days_ago`, waiting with the team."""
    brand = await _signed_up(platform, make_merchant, make_brand, email, "SUBMITTED")
    started = await platform.post(f"{FEE}/checkout", json={"plan_code": plan, "billing_period": period}, headers=brand.headers)
    assert started.status_code == 200, started.text
    order_id = started.json()["data"]["order_id"]
    ref = f"pay_{email.split('@')[0]}"
    _pay(rzp, order_id, ref, created_at=int((datetime.now(UTC) - timedelta(days=days_ago)).timestamp()))
    done = await platform.post(f"{FEE}/confirm", json=_signed(order_id, ref), headers=brand.headers)
    assert done.status_code == 200, done.text
    return brand


async def _team_store(platform, session, make_merchant, make_brand, admin, email):
    """Built by the team: setup fee recorded, now at Review, not public, first month not paid."""
    brand = await make_brand(await make_merchant(email), f"Team {email.split('@')[0]}", plan="TRIAL")
    body = {"amount": 50000, "reference": f"UPI-{email}", "paid_at": datetime.now(UTC).isoformat(), "kind": "setup_fee", "plan_code": "BASIC", "billing_period": "monthly"}
    assert (await platform.post(f"{ADMIN}/brands/{brand.id}/payments", json=body, headers=admin.headers)).status_code == 201
    moved = await platform.put(f"{ADMIN}/clients/{brand.id}/setup", json={"stage": "REVIEW"}, headers=admin.headers)
    assert moved.status_code == 200, moved.text
    return brand


# ------------------------------------------------------------ 1. preview


async def test_a_paid_sign_up_sees_its_preview_and_asks_for_changes_before_live(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    admin = await make_merchant("ops1@p1.example.com", platform_admin=True)
    brand = await _paid_sign_up(platform, session, make_merchant, make_brand, rzp, "preview@p1.example.com")
    await platform.put(f"{ADMIN}/clients/{brand.id}/setup", json={"stage": "REVIEW"}, headers=admin.headers)
    host = {"Host": f"{brand.subdomain}.localhost"}

    life = (await platform.get("/api/v1/brand/lifecycle", headers=brand.headers)).json()["data"]
    token = life["preview_url"].split("preview=")[1]
    public = await platform.get(RESOLVE, headers=host)
    preview = await platform.get(RESOLVE, headers={**host, "X-Store-Preview": token})
    change = await platform.post("/api/v1/brand/change-requests", json={"description": "Bigger logo"}, headers=brand.headers)
    client = (await platform.get(f"{ADMIN}/clients/{brand.id}", headers=admin.headers)).json()["data"]

    assert life["first_payment_done"] is True
    assert public.status_code == 404 and preview.status_code == 200
    assert change.status_code == 201
    assert "preview=" in client["preview_url"]


# ---------------------------------------------------------- 2. make live


@pytest.mark.parametrize("screen", ["sign-ups", "client", "stage"])
async def test_every_make_live_does_the_whole_job_once(screen, platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    admin = await make_merchant("ops2@p1.example.com", platform_admin=True)
    brand = await _paid_sign_up(platform, session, make_merchant, make_brand, rzp, f"{screen}@p1.example.com")
    before = datetime.now(UTC)

    async def go():
        if screen == "sign-ups":
            return await platform.post(f"{ADMIN}/applications/{brand.id}/live", headers=admin.headers)
        if screen == "client":
            return await platform.post(f"{ADMIN}/clients/{brand.id}/live", headers=admin.headers)
        return await platform.put(f"{ADMIN}/clients/{brand.id}/setup", json={"stage": "LIVE"}, headers=admin.headers)

    first = await go()
    assert first.status_code == 200, first.text
    sub = await _one(session, BrandSubscription, brand)
    start, end = sub.current_period_start, sub.current_period_end
    await go()  # clicking again changes nothing

    store, setup, app = await _one(session, Store, brand), await _one(session, StoreSetup, brand), await _one(session, StoreApplication, brand)
    sub = await _one(session, BrandSubscription, brand)
    assert store.published and store.published_at and setup.stage == "LIVE" and setup.live_at and app.status == "LIVE"
    assert sub.status == "ACTIVE" and before - timedelta(seconds=5) <= start and (sub.current_period_start, sub.current_period_end) == (start, end)
    assert len(await _mails(session, "application-live")) == 1


async def test_make_live_without_a_first_payment_warns_and_needs_confirming(platform, session, make_merchant, make_brand):
    admin = await make_merchant("ops3@p1.example.com", platform_admin=True)
    brand = await _team_store(platform, session, make_merchant, make_brand, admin, "unpaid@p1.example.com")

    warned = await platform.post(f"{ADMIN}/clients/{brand.id}/live", headers=admin.headers)
    by_stage = await platform.put(f"{ADMIN}/clients/{brand.id}/setup", json={"stage": "LIVE"}, headers=admin.headers)
    still_closed = not (await _one(session, Store, brand)).published
    confirmed = await platform.post(f"{ADMIN}/clients/{brand.id}/live", json={"confirm_unpaid": True}, headers=admin.headers)

    assert warned.status_code == 409 and warned.json()["error"]["code"] == "FIRST_PAYMENT_MISSING"
    assert "no first payment" in warned.json()["message"].lower()
    assert by_stage.status_code == 409 and still_closed
    assert confirmed.status_code == 200, confirmed.text
    assert (await _one(session, Store, brand)).published and (await _one(session, StoreSetup, brand)).stage == "LIVE"


async def test_make_live_finishes_a_store_that_is_open_but_still_at_review(platform, session, make_merchant, make_brand):
    """Camaleon's state: public, sign-up LIVE, stage Review."""
    admin = await make_merchant("ops4@p1.example.com", platform_admin=True)
    brand = await _team_store(platform, session, make_merchant, make_brand, admin, "halflive@p1.example.com")
    store = await _one(session, Store, brand)
    store.published, store.published_at = True, datetime.now(UTC) - timedelta(days=2)
    await session.commit()

    done = await platform.post(f"{ADMIN}/clients/{brand.id}/live", json={"confirm_unpaid": True}, headers=admin.headers)

    assert done.status_code == 200, done.text
    assert done.json()["data"]["setup"]["stage"] == "LIVE"


async def test_moving_to_first_payment_does_not_start_the_paid_month(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    admin = await make_merchant("ops5@p1.example.com", platform_admin=True)
    brand = await _paid_sign_up(platform, session, make_merchant, make_brand, rzp, "early@p1.example.com")

    await platform.put(f"{ADMIN}/clients/{brand.id}/setup", json={"stage": "FIRST_PAYMENT"}, headers=admin.headers)

    assert (await _one(session, PlanPayment, brand)).awaiting_go_live is True


# ------------------------------------------------------- 3. review email


async def test_the_review_email_does_not_ask_for_a_month_already_paid(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    admin = await make_merchant("ops6@p1.example.com", platform_admin=True)
    paid = await _paid_sign_up(platform, session, make_merchant, make_brand, rzp, "paidrev@p1.example.com")
    await platform.put(f"{ADMIN}/clients/{paid.id}/setup", json={"stage": "REVIEW"}, headers=admin.headers)
    await _team_store(platform, session, make_merchant, make_brand, admin, "unpaidrev@p1.example.com")

    text = {m.to_address: m.text_body for m in await _mails(session, "ready-for-review")}

    assert "already paid" in text["paidrev@p1.example.com"] and "then Pay" not in text["paidrev@p1.example.com"]
    assert "₹699.00" in text["unpaidrev@p1.example.com"] and "then Pay" in text["unpaidrev@p1.example.com"]


# ------------------------------- 14. the paid period runs from the live date


@pytest.mark.parametrize(("plan", "period"), [("BASIC", "monthly"), ("PRO", "monthly"), ("BASIC", "yearly"), ("PRO", "yearly")])
async def test_live_7_days_after_paying_is_next_charged_one_period_after_the_live_date(
    plan, period, platform, session, make_merchant, make_brand, rzp  # noqa: F811
):
    admin = await make_merchant("ops7@p1.example.com", platform_admin=True)
    brand = await _paid_sign_up(platform, session, make_merchant, make_brand, rzp, "seven@p1.example.com", plan=plan, period=period, days_ago=7)
    live_at = datetime.now(UTC)
    assert (await platform.post(f"{ADMIN}/clients/{brand.id}/live", headers=admin.headers)).status_code == 200
    [payment] = (await session.scalars(select(PlanPayment).where(PlanPayment.tenant_id == brand.id))).all()
    sub = await _one(session, BrandSubscription, brand)
    due = sub.current_period_end

    # Paid 7 days before going live; the period, and so the next charge, counts from the live day.
    assert (live_at - payment.paid_at).days >= 6
    assert abs(due - add_period(live_at, period)) < timedelta(minutes=1)
    assert due - payment.paid_at > timedelta(days=34 if period == "monthly" else 371)

    # Automatic payments set up near the end: Razorpay's own first charge is on that same date.
    real = datetime.now
    from app.subscriptions import billing

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return due - timedelta(days=2) if tz else real()

    original = billing.datetime
    billing.datetime = Later
    try:
        started = await platform.post(f"{BILLING}/checkout", json={"plan_code": plan, "billing_period": period}, headers=brand.headers)
    finally:
        billing.datetime = original
    assert started.status_code == 200, started.text
    [create] = [c for c in rzp["calls"] if c[0] == "POST" and c[1] == "/subscriptions"]
    assert create[2]["start_at"] == int(due.timestamp())
    assert "addons" not in create[2]


async def test_the_receipt_of_a_yearly_sign_up_says_first_year(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    await _paid_sign_up(platform, session, make_merchant, make_brand, rzp, "yearly@p1.example.com", period="yearly")
    receipt = (await _mails(session, "payment-received"))[-1].text_body
    assert "One-time setup fee: ₹500.00. First year of Basic" in receipt


async def test_paying_online_at_review_waits_for_go_live_too(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    """A store the team built pays at Review: a one-time payment, not a subscription dated from today."""
    admin = await make_merchant("ops8@p1.example.com", platform_admin=True)
    brand = await _team_store(platform, session, make_merchant, make_brand, admin, "atreview@p1.example.com")

    started = await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC", "billing_period": "monthly"}, headers=brand.headers)
    assert started.status_code == 200, started.text
    data = started.json()["data"]
    assert (data["amount"], data["setup_fee"]) == (69900, 0)
    assert not [c for c in rzp["calls"] if c[1] == "/subscriptions"]
    paid = _pay(rzp, data["order_id"], "pay_review", created_at=int((datetime.now(UTC) - timedelta(days=7)).timestamp()))
    # The browser never came back: the webhook alone records it, once.
    assert (await _webhook(platform, paid, "evt_review")).status_code == 200
    await platform.post(f"{FEE}/confirm", json=_signed(data["order_id"], "pay_review"), headers=brand.headers)
    waiting = await _one(session, PlanPayment, brand)  # any row; counted below
    receipt = (await _mails(session, "payment-received"))[-1].text_body
    assert "setup fee" not in receipt and "First month of Basic: ₹699.00, starting on the day" in receipt
    count = await session.scalar(select(func.count()).where(PlanPayment.tenant_id == brand.id, PlanPayment.kind == "plan"))
    live_at = datetime.now(UTC)
    live = await platform.post(f"{ADMIN}/clients/{brand.id}/live", headers=admin.headers)

    assert waiting is not None and count == 1
    assert live.status_code == 200, live.text
    sub = await _one(session, BrandSubscription, brand)
    assert abs(sub.current_period_end - add_period(live_at, "monthly")) < timedelta(minutes=1)


async def test_an_open_store_at_review_still_pays_by_subscription_from_today(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    """Camaleon: already open to shoppers, so its month starts the day it pays."""
    admin = await make_merchant("ops9@p1.example.com", platform_admin=True)
    brand = await _team_store(platform, session, make_merchant, make_brand, admin, "openreview@p1.example.com")
    store = await _one(session, Store, brand)
    store.published, store.published_at = True, datetime.now(UTC)
    await session.commit()

    started = await platform.post(f"{BILLING}/checkout", json={"plan_code": "BASIC", "billing_period": "monthly"}, headers=brand.headers)
    sub_id = started.json()["data"]["subscription_id"]
    sig = hmac.new(KEY_SECRET.encode(), f"pay_c|{sub_id}".encode(), hashlib.sha256).hexdigest()
    done = await platform.post(f"{BILLING}/confirm", headers=brand.headers,
                               json={"razorpay_payment_id": "pay_c", "razorpay_subscription_id": sub_id, "razorpay_signature": sig})  # fmt: skip

    assert done.status_code == 200, done.text
    assert started.json()["data"]["first_charge"] == 69900
    sub = await _one(session, BrandSubscription, brand)
    assert abs(sub.current_period_end - add_period(datetime.now(UTC), "monthly")) < timedelta(minutes=1)


@pytest.mark.parametrize(("live", "period", "due"), [
    ("2026-12-23", "monthly", "2027-01-23"), ("2026-12-31", "monthly", "2027-01-31"), ("2027-01-30", "monthly", "2027-02-28"),
    ("2027-03-31", "monthly", "2027-04-30"), ("2026-12-31", "yearly", "2027-12-31"), ("2028-02-29", "yearly", "2029-02-28"),
])  # fmt: skip
def test_one_period_later_is_the_same_day_or_the_months_last(live, period, due):
    assert add_period(datetime.fromisoformat(live), period) == datetime.fromisoformat(due)


# -------------------------------------------------------- 5. late payment


@pytest.fixture
def late_pause(monkeypatch):
    monkeypatch.setattr(get_settings(), "feature_late_pause", True)


async def _hand_billed(session, make_merchant, make_brand, email, *, late_days: float):
    brand = await make_brand(await make_merchant(email), f"Late {email.split('@')[0]}", plan="BASIC")
    sub = await _one(session, BrandSubscription, brand)
    end = datetime.now(UTC) - timedelta(days=late_days)
    sub.billing_provider, sub.setup_fee_paid_at = "offline", end - timedelta(days=40)
    sub.current_period_start, sub.current_period_end = end - timedelta(days=30), end
    await session.commit()
    return brand


async def test_a_hand_billed_store_pauses_7_days_late_only_with_the_switch_on(session, make_merchant, make_brand, monkeypatch):
    late = await _one(session, BrandSubscription, await _hand_billed(session, make_merchant, make_brand, "l8@p1.example.com", late_days=8))
    soon = await _one(session, BrandSubscription, await _hand_billed(session, make_merchant, make_brand, "l6@p1.example.com", late_days=6))

    assert not lapsed(late)
    monkeypatch.setattr(get_settings(), "feature_late_pause", True)
    assert lapsed(late) and not lapsed(soon)
    late.billing_exempt = True
    assert not lapsed(late)


async def test_a_plan_the_team_set_with_no_payment_expected_stays_open(platform, session, make_merchant, make_brand, late_pause):
    brand = await _hand_billed(session, make_merchant, make_brand, "free@p1.example.com", late_days=20)
    sub = await _one(session, BrandSubscription, brand)
    sub.billing_provider = "manual"
    await session.commit()
    assert not lapsed(sub)


async def _all_sent(session):
    from sqlalchemy import update

    from app.notifications.models import OutboxEmail

    await session.execute(update(OutboxEmail).values(status="SENT"))
    await session.commit()


async def test_a_store_never_pauses_before_a_reminder_has_been_sent(session, make_merchant, make_brand, late_pause):
    brand = await _hand_billed(session, make_merchant, make_brand, "unsent@p1.example.com", late_days=0)
    sub = await _one(session, BrandSubscription, brand)
    end = sub.current_period_end
    seventh = end + timedelta(days=7, minutes=5)

    await queue_account_notices(session, now=end + timedelta(days=0.1))  # queued, but the email never leaves
    await queue_account_notices(session, now=end + timedelta(days=6.5))
    assert not lapsed(sub, seventh) and not lapsed(sub, end + timedelta(days=9))
    told = select(TeamNotification.title).where(TeamNotification.tenant_id == brand.id, TeamNotification.dedupe_key.startswith("unreminded:"))
    assert len((await session.scalars(told)).all()) == 1

    await _all_sent(session)
    await queue_account_notices(session, now=end + timedelta(days=9))
    assert lapsed(sub, end + timedelta(days=9.6))  # reminded, and the extra days are over


async def test_a_store_already_very_late_is_reminded_first(session, make_merchant, make_brand, late_pause):
    """E.g. the switch is turned on while a store is weeks late."""
    brand = await _hand_billed(session, make_merchant, make_brand, "weeks@p1.example.com", late_days=20)
    sub = await _one(session, BrandSubscription, brand)
    await queue_account_notices(session)
    assert not lapsed(sub) and len(await _mails(session, "payment-overdue")) == 1


async def test_reminders_before_a_late_store_pauses(session, make_merchant, make_brand, late_pause):
    brand = await _hand_billed(session, make_merchant, make_brand, "remind@p1.example.com", late_days=0)
    end = (await _one(session, BrandSubscription, brand)).current_period_end
    for days in (-5, -4, 0.1, 1, 3.1, 4, 6.1, 6.5, 8, 9):
        await queue_account_notices(session, now=end + timedelta(days=days))
        await _all_sent(session)

    before, overdue = await _mails(session, "renewal-due"), await _mails(session, "payment-overdue")
    assert len(before) == 1 and len(overdue) == 3
    assert all(f"{end + timedelta(days=7):%d %b %Y}" in m.text_body for m in overdue)


async def test_extra_days_move_the_pause_date(platform, session, make_merchant, make_brand, late_pause):
    admin = await make_merchant("ops10@p1.example.com", platform_admin=True)
    brand = await _hand_billed(session, make_merchant, make_brand, "extra@p1.example.com", late_days=8)
    host = {"Host": f"{brand.subdomain}.localhost"}
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
    closed = await platform.get(RESOLVE, headers=host)

    given = await platform.put(f"{ADMIN}/clients/{brand.id}/late-payment", json={"extra_days": 5}, headers=admin.headers)
    opened = await platform.get(RESOLVE, headers=host)
    refused = await platform.put(f"{ADMIN}/clients/{brand.id}/late-payment", json={"extra_days": 5}, headers=brand.headers)

    assert closed.status_code == 404 and closed.json()["error"]["code"] == "STORE_PAUSED"
    assert given.status_code == 200, given.text
    pause_on = datetime.fromisoformat(given.json()["data"]["pause_on"])
    assert timedelta(days=4, hours=23) < pause_on - datetime.now(UTC) <= timedelta(days=5)
    assert opened.status_code == 200
    assert refused.status_code in (401, 403)


@pytest.mark.parametrize("provider", ["offline", "razorpay"])
async def test_a_never_pause_store_stays_open_and_the_team_is_told(provider, platform, session, make_merchant, make_brand, late_pause, monkeypatch):
    monkeypatch.setattr(get_settings(), "email_from_address", "team@p1.example.com")
    admin = await make_merchant("ops11@p1.example.com", platform_admin=True)
    brand = await _hand_billed(session, make_merchant, make_brand, "never@p1.example.com", late_days=9)
    sub = await _one(session, BrandSubscription, brand)
    sub.billing_provider = provider
    await session.commit()
    assert lapsed(sub)

    saved = await platform.put(f"{ADMIN}/clients/{brand.id}/late-payment", json={"never_auto_pause": True}, headers=admin.headers)
    sub = await _one(session, BrandSubscription, brand)
    first, again = await missed_payment_notices(session), await missed_payment_notices(session)
    await session.commit()

    assert saved.json()["data"]["never_auto_pause"] is True and saved.json()["data"]["pause_on"] is None
    assert not lapsed(sub) and (first, again) == (1, 0)
    assert await session.scalar(select(TeamNotification).where(TeamNotification.tenant_id == brand.id, TeamNotification.kind == "missed_payment"))
    assert [m.to_address for m in await _mails(session, "payment-missed-team")] == ["team@p1.example.com"]
    # Its own reminder never threatens a pause.
    await queue_account_notices(session, now=sub.current_period_end + timedelta(days=1))
    assert all("paused" not in m.text_body for m in await _mails(session, "payment-overdue"))
    # The team can still pause it by hand.
    sub.paused_at = datetime.now(UTC)
    assert lapsed(sub)


async def test_razorpay_ending_autopay_never_closes_a_never_pause_store(session, make_merchant, make_brand):
    from app.subscriptions.billing import _downgrade

    brand = await _hand_billed(session, make_merchant, make_brand, "ended@p1.example.com", late_days=1)
    sub = await _one(session, BrandSubscription, brand)
    sub.billing_provider, sub.external_subscription_id, sub.never_auto_pause = "razorpay", "sub_x", True
    await _downgrade(session, sub)
    assert not lapsed(sub) and sub.external_subscription_id is None

    # The owner cancelling is their choice: the store still closes.
    sub.status, sub.billing_provider, sub.cancel_at_period_end = "ACTIVE", "razorpay", True
    await _downgrade(session, sub)
    assert lapsed(sub)


# ------------------------------------------------- 4. shopper order emails


async def test_shopper_order_emails_have_their_own_switch(session, monkeypatch):
    from app.notifications import email

    settings = get_settings()
    monkeypatch.setattr(settings, "email_audience", "clients")

    async def queue(key, kind="order-confirmation"):
        return await email.enqueue(session, kind=kind, dedupe_key=key, to="s@example.com", subject="s", text="t")

    assert not await queue("off")
    monkeypatch.setattr(settings, "feature_shopper_order_emails", True)
    assert await queue("on")
    assert not await queue("cart", "cart-reminder")  # only order emails


async def test_order_emails_held_for_days_are_not_sent_when_switched_on(session, monkeypatch):
    from app.notifications import email
    from tests.orders.test_order_emails import FakeTransport

    settings, sent = get_settings(), []
    for name in ("old", "new"):
        await email.enqueue(session, kind="order-confirmation", dedupe_key=name, to=f"{name}@example.com", subject="s", text="t")
    old = await session.scalar(select(OutboxEmail).where(OutboxEmail.dedupe_key == "old"))
    old.created_at = datetime.now(UTC) - timedelta(days=4)
    await session.commit()
    monkeypatch.setattr(settings, "email_audience", "clients")
    monkeypatch.setattr(settings, "feature_shopper_order_emails", True)
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.test")
    monkeypatch.setattr(email, "open_transport", lambda: FakeTransport(sent))

    await email.send_due(session)

    assert [m["To"] for m in sent] == ["new@example.com"]
    await session.refresh(old)
    assert old.status == EmailStatus.PENDING
