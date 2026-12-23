"""The dashboard's "payment due" message: shown only when there is something to pay, never to a store that owes nothing."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from tests.brands.test_billing import BILLING
from tests.brands.test_launch_readiness import _brand, _go_live, _pay, _signed, _sub, rzp  # noqa: F401

FEE = "/api/v1/brand/billing/setup-fee"


async def _due(platform, brand):
    return (await platform.get(BILLING, headers=brand.headers)).json()["data"]["payment_due"]


async def _set(session, brand, **values):
    sub = await _sub(session, brand.id)
    sub.current_period_start = _in(-60)
    for key, value in values.items():
        setattr(sub, key, value)
    await session.commit()


def _in(days: float) -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=days)


async def test_a_store_opened_before_its_first_payment_is_asked_for_it(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _brand(session, make_merchant, make_brand, "Openfirst")
    await _set(session, brand, setup_fee_paid_at=_in(-8), current_period_end=_in(-2))
    assert await _due(platform, brand) is None  # still being built

    await _go_live(session, brand.id)

    assert await _due(platform, brand) == {"kind": "first", "due_at": None, "pauses_at": None, "never_pauses": False}
    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]
    assert data["next_payment"]["total"] == 69900 and data["checkout_open"] is True and data["paused"] is False


async def test_nothing_is_asked_of_a_new_or_prepaid_store(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _brand(session, make_merchant, make_brand, "Prepaid")
    assert await _due(platform, brand) is None  # registered: pays when ready
    order_id = (await platform.post(f"{FEE}/checkout", json={"plan_code": "BASIC"}, headers=brand.headers)).json()["data"]["order_id"]
    _pay(rzp, order_id, "pay_due")
    await platform.post(f"{FEE}/confirm", json=_signed(order_id, "pay_due"), headers=brand.headers)
    assert await _due(platform, brand) is None  # paid, being built
    await _go_live(session, brand.id)
    assert await _due(platform, brand) is None  # the paid month has just started


@pytest.mark.parametrize("ends_in, kind", [(4, None), (2, "soon"), (-1, "late")])
async def test_a_renewal_paid_by_hand(platform, session, make_merchant, make_brand, rzp, ends_in, kind):  # noqa: F811
    brand = await _brand(session, make_merchant, make_brand, f"Renewal{abs(ends_in)}")
    end = _in(ends_in)
    await _set(session, brand, status="ACTIVE", billing_provider="offline", setup_fee_paid_at=_in(-30), current_period_end=end)

    due = await _due(platform, brand)

    assert (due and due["kind"]) == kind
    if due:
        assert datetime.fromisoformat(due["due_at"]) == end
        assert due["pauses_at"] is None  # stores billed by hand do not pause by themselves (FEATURE_LATE_PAUSE off)


async def test_a_failed_automatic_payment_and_its_pause_date(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _brand(session, make_merchant, make_brand, "Failed")
    since = _in(-2)
    await _set(session, brand, status="PAST_DUE", billing_provider="razorpay", setup_fee_paid_at=_in(-40), past_due_since=since, current_period_end=since)

    due = await _due(platform, brand)
    assert due["kind"] == "autopay_failed"
    assert datetime.fromisoformat(due["pauses_at"]) == since + timedelta(days=7)

    await _set(session, brand, never_auto_pause=True)
    assert (await _due(platform, brand))["pauses_at"] is None


@pytest.mark.parametrize("values", [
    {"status": "ACTIVE", "billing_provider": "razorpay"},  # Razorpay takes the renewal itself
    {"status": "ACTIVE", "billing_provider": "manual"},  # rolls on by itself
    {"status": "ACTIVE", "billing_provider": "offline", "billing_exempt": True},  # the demo store
    {"status": "ACTIVE", "billing_provider": "offline", "cancel_at_period_end": True},  # cancelled by the client
    {"status": "ACTIVE", "billing_provider": "offline", "paused_at": datetime(2026, 12, 1, tzinfo=timezone.utc)},  # the paused message covers it
])  # fmt: skip
async def test_no_message_when_nothing_is_owed_or_another_one_covers_it(platform, session, make_merchant, make_brand, rzp, values):  # noqa: F811
    brand = await _brand(session, make_merchant, make_brand, "Quiet")
    await _set(session, brand, **{"setup_fee_paid_at": _in(-30), "current_period_end": _in(1), **values})
    assert await _due(platform, brand) is None


async def test_a_store_never_paused_automatically_is_marked_so_nothing_says_it_will_close(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _brand(session, make_merchant, make_brand, "Neverpause")
    await _set(session, brand, setup_fee_paid_at=_in(-8), never_auto_pause=True)
    await _go_live(session, brand.id)
    assert (await _due(platform, brand)) == {"kind": "first", "due_at": None, "pauses_at": None, "never_pauses": True}

    await _set(session, brand, status="ACTIVE", billing_provider="offline", current_period_end=_in(-1))
    late = await _due(platform, brand)
    assert (late["kind"], late["pauses_at"], late["never_pauses"]) == ("late", None, True)


@pytest.mark.parametrize("ends_in", [2, -1])
async def test_the_reminder_emails_of_such_a_store_do_not_say_it_will_close(session, make_merchant, make_brand, ends_in):
    from sqlalchemy import select

    from app.notifications import client_notices
    from app.notifications.models import OutboxEmail

    for name, never in (("Stays", True), ("Usual", False)):
        brand = await _brand(session, make_merchant, make_brand, f"{name}{abs(ends_in)}")
        await _set(session, brand, status="ACTIVE", billing_provider="offline", setup_fee_paid_at=_in(-60), current_period_end=_in(ends_in), never_auto_pause=never)
        await client_notices.queue_account_notices(session)
        mails = (await session.scalars(select(OutboxEmail).where(OutboxEmail.tenant_id == brand.id, OutboxEmail.kind.in_(("renewal-due", "payment-overdue"))))).all()
        assert len(mails) == 1
        text = " ".join(str(getattr(mails[0], c.name)) for c in OutboxEmail.__table__.columns)
        assert ("store open" in text) is not never and ("paused" not in text or not never)
