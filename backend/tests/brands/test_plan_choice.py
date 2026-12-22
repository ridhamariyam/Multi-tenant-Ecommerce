"""The plan chosen at sign-up is remembered: billing shows it, lets the client switch, and charges that plan."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.onboarding.models import StoreApplication
from app.subscriptions.models import SignupOrder
from tests.brands.test_billing import BILLING
from tests.brands.test_launch_readiness import rzp  # noqa: F401

APP = "/api/v1/brand/application"


async def _new(make_merchant, make_brand, email):
    return await make_brand(await make_merchant(email), email.split("@")[0], plan="TRIAL")


async def _billing(platform, brand):
    return (await platform.get(BILLING, headers=brand.headers)).json()["data"]


@pytest.mark.parametrize("plan, price, total", [("PRO", 149900, 199900), ("BASIC", 69900, 119900)])
async def test_the_chosen_plan_is_shown_and_charged(platform, session, make_merchant, make_brand, rzp, plan, price, total):  # noqa: F811
    brand = await _new(make_merchant, make_brand, f"{plan.lower()}@choice.example.com")
    saved = await platform.put(APP, json={"answers": {}, "plan_code": plan}, headers=brand.headers)  # sign-up, then "Skip for now"
    assert saved.status_code == 200, saved.text

    data = await _billing(platform, brand)
    assert data["plan_choice"]["plan_code"] == plan and data["not_paid_yet"] is True
    assert (data["next_payment"]["plan_code"], data["next_payment"]["subscription_amount"], data["next_payment"]["total"]) == (plan, price, total)
    started = (await platform.post(f"{BILLING}/checkout", json={"plan_code": plan}, headers=brand.headers)).json()["data"]
    assert (started["plan_code"], started["amount"]) == (plan, total)


async def test_switching_before_paying_changes_what_is_shown_and_charged(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _new(make_merchant, make_brand, "switch@choice.example.com")
    await platform.put(APP, json={"answers": {"shop": {"town": "Kochi"}}, "plan_code": "PRO"}, headers=brand.headers)

    totals = {(o["plan_code"], o["billing_period"]): o["total"] for o in (await _billing(platform, brand))["plan_choice"]["options"]}
    assert totals == {("BASIC", "monthly"): 119900, ("PRO", "monthly"): 199900, ("BASIC", "yearly"): 819900, ("PRO", "yearly"): 1699900}

    for code, period, total in (("BASIC", "monthly", 119900), ("PRO", "yearly", 1699900), ("PRO", "monthly", 199900)):
        r = await platform.put(f"{BILLING}/plan-choice", json={"plan_code": code, "billing_period": period}, headers=brand.headers)
        assert r.status_code == 200, r.text
        now = r.json()["data"]
        assert (now["plan_choice"]["plan_code"], now["plan_choice"]["billing_period"], now["next_payment"]["total"]) == (code, period, total)
        started = (await platform.post(f"{BILLING}/checkout", json={"plan_code": code, "billing_period": period}, headers=brand.headers)).json()["data"]
        assert started["amount"] == total
    app = await session.scalar(select(StoreApplication).where(StoreApplication.tenant_id == brand.id).execution_options(populate_existing=True))
    assert app.plan_code == "PRO" and app.answers["shop"]["town"] == "Kochi"  # the form keeps its answers, and the same plan


async def test_without_a_choice_it_is_basic_and_can_still_be_pro(platform, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _new(make_merchant, make_brand, "none@choice.example.com")
    assert (await _billing(platform, brand))["plan_choice"]["plan_code"] == "BASIC"
    r = await platform.put(f"{BILLING}/plan-choice", json={"plan_code": "PRO"}, headers=brand.headers)
    assert r.json()["data"]["next_payment"]["total"] == 199900


async def test_a_paying_store_cannot_switch_this_way(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await make_brand(await make_merchant("paying@choice.example.com"), "Paying", plan="BASIC")
    assert (await _billing(platform, brand))["plan_choice"] is None
    r = await platform.put(f"{BILLING}/plan-choice", json={"plan_code": "PRO"}, headers=brand.headers)
    assert r.status_code == 409
    assert (await _billing(platform, brand))["plan"]["code"] == "BASIC"


async def test_only_plans_on_sale_can_be_chosen(platform, session, make_merchant, make_brand, rzp):  # noqa: F811
    brand = await _new(make_merchant, make_brand, "sale@choice.example.com")
    for code in ("GROWTH", "CUSTOM", "PLATFORM"):
        r = await platform.put(f"{BILLING}/plan-choice", json={"plan_code": code}, headers=brand.headers)
        assert r.status_code == 400, (code, r.text)
    assert (await session.scalars(select(SignupOrder).where(SignupOrder.tenant_id == brand.id))).all() == []
