"""The plans document: Basic ₹699 / ₹6,990 + ₹500 setup, Pro ₹1,499 / ₹14,990 + ₹1,500 setup; yearly is
always two months free (the December 2026 offer is no longer ended by the scheduler)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from app.subscriptions.models import SubscriptionPlan
from app.subscriptions.service import ensure_default_plans
from app.subscriptions.yearly_offer import OFFER_ENDS, end_yearly_offer


async def _plans(session) -> dict[str, SubscriptionPlan]:
    await ensure_default_plans(session)
    await session.commit()
    rows = (await session.scalars(select(SubscriptionPlan).where(SubscriptionPlan.code.in_(("BASIC", "PRO"))))).all()
    for row in rows:
        await session.refresh(row)
    return {p.code: p for p in rows}


async def test_the_public_price_list(platform, session):
    plans = {p["code"]: p for p in (await platform.get("/api/v1/plans")).json()["data"]}
    pro = (await _plans(session))["PRO"]

    assert list(plans) == ["BASIC", "PRO"]  # Basic and Pro on sale (f3a5b7c9d1e3)
    assert (plans["BASIC"]["monthly_price"], plans["BASIC"]["yearly_price"], plans["BASIC"]["setup_fee"]) == (69900, 699000, 50000)
    assert (pro.monthly_price, pro.yearly_price, pro.setup_fee, pro.is_public) == (149900, 1499000, 150000, True)


def test_the_offer_ends_at_midnight_in_india_on_new_year():
    assert OFFER_ENDS == datetime(2026, 12, 31, 18, 30, tzinfo=timezone.utc)


async def test_nothing_changes_while_the_offer_runs(session):
    changed = await end_yearly_offer(session, now=datetime(2026, 12, 31, 18, 29, tzinfo=timezone.utc))

    plans = await _plans(session)
    assert changed == [] and plans["BASIC"].yearly_price == 699000 and plans["PRO"].yearly_price == 1499000


async def test_after_the_offer_yearly_is_one_month_free_and_razorpay_gets_a_new_plan(session):
    plans = await _plans(session)
    plans["BASIC"].razorpay_yearly_plan_id = "plan_old_yearly"
    plans["BASIC"].razorpay_plan_id = "plan_monthly"
    await session.commit()

    changed = await end_yearly_offer(session, now=OFFER_ENDS)
    again = await end_yearly_offer(session, now=OFFER_ENDS)

    plans = await _plans(session)
    assert sorted(changed) == ["BASIC", "PRO"] and again == []
    assert plans["BASIC"].yearly_price == 768900 and plans["PRO"].yearly_price == 1648900
    assert plans["BASIC"].razorpay_yearly_plan_id is None and plans["BASIC"].razorpay_plan_id == "plan_monthly"


async def test_a_yearly_price_the_operator_changed_by_hand_is_left_alone(session):
    plans = await _plans(session)
    plans["PRO"].yearly_price = 1500000
    await session.commit()

    changed = await end_yearly_offer(session, now=OFFER_ENDS)

    assert "PRO" not in changed and (await _plans(session))["PRO"].yearly_price == 1500000


def test_the_scheduler_ends_the_new_year_offer():
    # Two months free on yearly until 31 Dec 2026, then one month free.
    from app.commands import scheduler

    assert "yearly-offer" in {job.name for job in scheduler._jobs()}
