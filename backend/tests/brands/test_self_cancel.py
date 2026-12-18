"""Clients cancel their plan from the console (2026-12-18).

Every client pays by hand (payment links, recorded payments), so a cancel there
just stops the plan at the end of the period paid for: the store stays open
until then, reminders stop, then it closes. Nothing is deleted; paying again
reopens it, and "Keep my plan" undoes the cancel before the date.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.notifications.models import OutboxEmail
from app.subscriptions.models import BrandSubscription
from app.subscriptions.service import lapsed
from tests.brands.test_basic_billing_in_setup import _in_setup, no_razorpay  # noqa: F401

BILLING = "/api/v1/brand/billing"


async def _sub(session, brand) -> BrandSubscription:
    session.expire_all()
    return await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))


async def _kinds(session, brand) -> list[str]:
    return sorted((await session.scalars(select(OutboxEmail.kind).where(OutboxEmail.tenant_id == brand.id))).all())


async def test_a_hand_paid_plan_cancels_at_the_end_of_the_paid_period(platform, session, make_merchant, make_brand, no_razorpay):  # noqa: F811
    brand = await make_brand(await make_merchant("cancel@self.example.com"), "Cancel Co", plan="BASIC")
    sub = await _sub(session, brand)
    assert sub.billing_provider != "razorpay"
    end = sub.current_period_end

    response = await platform.post(f"{BILLING}/cancel", headers=brand.headers)

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["subscription"]["cancel_at_period_end"] is True
    assert data["paused"] is False  # open until the period ends
    sub = await _sub(session, brand)
    assert not lapsed(sub, end - timedelta(minutes=1))
    assert lapsed(sub, end + timedelta(minutes=1))  # then it closes
    assert {"plan-cancelled", "plan-cancelled-team"} <= set(await _kinds(session, brand))

    again = await platform.post(f"{BILLING}/cancel", headers=brand.headers)
    assert again.status_code == 200  # cancelling twice changes nothing
    assert (await _kinds(session, brand)).count("plan-cancelled") == 1


async def test_keep_my_plan_undoes_the_cancel(platform, session, make_merchant, make_brand, no_razorpay):  # noqa: F811
    brand = await make_brand(await make_merchant("keep@self.example.com"), "Keep Co", plan="BASIC")
    await platform.post(f"{BILLING}/cancel", headers=brand.headers)

    response = await platform.post(f"{BILLING}/resume", headers=brand.headers)

    assert response.status_code == 200, response.text
    assert response.json()["data"]["subscription"]["cancel_at_period_end"] is False
    sub = await _sub(session, brand)
    assert not lapsed(sub, sub.current_period_end + timedelta(days=1))  # rolls on as before
    refused = await platform.post(f"{BILLING}/resume", headers=brand.headers)
    assert refused.status_code == 409


async def test_a_store_in_setup_cannot_cancel_from_the_console(platform, session, make_merchant, make_brand, no_razorpay):  # noqa: F811
    brand = await _in_setup(session, make_merchant, make_brand, "setupcancel@self.example.com")

    response = await platform.post(f"{BILLING}/cancel", headers=brand.headers)

    assert response.status_code == 409
    assert "still being built" in response.json()["error"]["message"]
    assert (await _sub(session, brand)).cancel_at_period_end is False


async def test_a_cancelled_plan_gets_no_payment_reminders(platform, session, make_merchant, make_brand, no_razorpay):  # noqa: F811
    from app.notifications.client_notices import queue_account_notices

    brand = await make_brand(await make_merchant("quiet@self.example.com"), "Quiet Co", plan="BASIC")
    sub = await _sub(session, brand)
    sub.current_period_end = datetime.now(timezone.utc) + timedelta(days=2)  # inside the reminder window
    await session.commit()
    await platform.post(f"{BILLING}/cancel", headers=brand.headers)

    await queue_account_notices(session)
    await session.commit()

    kinds = await _kinds(session, brand)
    assert "renewal-due" not in kinds and "payment-overdue" not in kinds
