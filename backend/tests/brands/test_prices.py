"""Prices from 19 Dec 2026: Basic ₹699 + ₹500 setup (₹1,199 to start), Pro ₹1,499 + ₹1,500 setup
(₹2,999), Custom from ₹1,999 + ₹9,999 setup (₹11,998). Yearly is 11 months (one month free); the
December 2026 offer and its scheduler job are gone."""

from __future__ import annotations

from sqlalchemy import select

from app.subscriptions.models import SubscriptionPlan
from app.subscriptions.service import ensure_default_plans


async def _plans(session) -> dict[str, SubscriptionPlan]:
    await ensure_default_plans(session)
    await session.commit()
    rows = (await session.scalars(select(SubscriptionPlan).where(SubscriptionPlan.code.in_(("BASIC", "PRO", "CUSTOM"))))).all()
    for row in rows:
        await session.refresh(row)
    return {p.code: p for p in rows}


async def test_the_public_price_list(platform, session):
    plans = {p["code"]: p for p in (await platform.get("/api/v1/plans")).json()["data"]}
    pro = (await _plans(session))["PRO"]

    assert list(plans) == ["BASIC", "PRO"]  # Basic and Pro on sale (f3a5b7c9d1e3)
    assert (plans["BASIC"]["monthly_price"], plans["BASIC"]["yearly_price"], plans["BASIC"]["setup_fee"]) == (69900, 768900, 50000)
    assert (pro.monthly_price, pro.yearly_price, pro.setup_fee, pro.is_public) == (149900, 1648900, 150000, True)


async def test_what_a_new_client_pays_to_start(session):
    plans = await _plans(session)

    starts = {code: p.setup_fee + p.monthly_price for code, p in plans.items()}
    assert starts == {"BASIC": 119900, "PRO": 299900, "CUSTOM": 1199800}


async def test_custom_starting_prices_are_public(platform, session):
    custom = (await platform.get("/api/v1/plans/custom")).json()["data"]

    assert (custom["code"], custom["monthly_price"], custom["setup_fee"]) == ("CUSTOM", 199900, 999900)


def test_the_december_offer_job_is_gone():
    from app.commands import scheduler

    assert "yearly-offer" not in {job.name for job in scheduler._jobs()}
