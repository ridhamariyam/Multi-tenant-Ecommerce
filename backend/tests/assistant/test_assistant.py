"""The owner's assistant: only this store's figures, no made-up numbers, 100 questions a month, Pro only."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select

from app.assistant import service
from app.assistant.facts import collect
from app.assistant.models import AssistantQuestion
from app.core.config import get_settings
from app.core.exceptions import ConflictError
from tests.brands.conftest import make_brand, make_merchant, platform  # noqa: F401
from tests.brands.test_plan_changes import _store as _live

ASK = "/api/v1/brand/assistant"


async def _ask(session, tenant, question):
    return (await service.ask(session, tenant.id, question, "owner@example.com"))["answer"]


async def test_the_answers_match_the_orders(session, tenant, customer_auth, order_in):
    first = await order_in(customer_auth, quantity=2)
    second = await order_in(customer_auth)
    total = float(first["total_amount"]) + float(second["total_amount"])
    answer = await _ask(session, tenant, "How much did I sell today?")
    assert "2 orders" in answer and f"₹{total:,.2f}".removesuffix(".00") in answer
    assert "0 orders" in await _ask(session, tenant, "How many orders yesterday?")
    assert "(3 sold)" in await _ask(session, tenant, "What are my best sellers?")
    assert "pending 2" in await _ask(session, tenant, "How many orders are pending?")
    assert await _ask(session, tenant, "What will the weather be?") == service.CANT


async def test_no_shopper_details_leave_the_server(session, tenant, customer_auth, order_in):
    order = await order_in(customer_auth)
    sent = json.dumps(await collect(session, tenant.id, "INR", datetime.now(timezone.utc)))
    a = order["delivery_address"]
    for private in (a["full_name"], a["phone"], a["phone"][-10:], a["postal_code"], a["address_line_1"], order["order_number"]):
        assert private not in sent


async def test_another_store_sees_none_of_it(session, tenant, other_tenant, customer_auth, order_in):
    await order_in(customer_auth)
    facts = await collect(session, other_tenant.id, "INR", datetime.now(timezone.utc))
    assert facts["periods"]["last 12 months"]["orders"] == 0 and facts["orders_by_status_now"] == {} and facts["products_on_sale"] == 0


@pytest.mark.parametrize(
    ("said", "shown"),
    [
        ("You had {today.orders} order today, worth {today.sales}.", "You had 1 order today, worth ₹999."),
        ("In the last 7 days: { last 7 days.orders }.", "In the last 7 days: 1."),
        ("Your best seller is {this month.best_sellers.1.product}.", "Your best seller is T-Shirt 1."),
        ("T-Shirt 1 sold best.", "T-Shirt 1 sold best."),
        ("You had 7 orders today.", None),  # 7 is in "last 7 days", but it is not a count
        ("You had 1 order today.", None),  # right by luck is still a guess
        ("You had {today.visitors} visitors.", None),
        ("About ₹98,765.43 today.", None),
        (None, None),
    ],
)
async def test_every_number_comes_from_the_store_not_from_claude(session, tenant, customer_auth, order_in, monkeypatch, said, shown):
    await order_in(customer_auth)

    async def fake(question, facts):
        return said

    monkeypatch.setattr(get_settings(), "anthropic_api_key", "test-key")
    monkeypatch.setattr(service, "_claude", fake)
    answer = await _ask(session, tenant, "How many orders today?")
    assert answer == (shown or "Today: 1 order, ₹999 in sales, average order ₹999.")


async def test_100_questions_a_month(session, tenant, monkeypatch):
    monkeypatch.setattr(service, "MONTHLY", 2)
    now = datetime(2026, 12, 23, 6, tzinfo=timezone.utc)
    session.expunge(tenant)  # its id stays readable after a rollback
    assert (await service.ask(session, tenant.id, "Sales today?", None, now))["left"] == 1
    await service.ask(session, tenant.id, "Sales today?", None, now)
    with pytest.raises(ConflictError, match="next month"):
        await service.ask(session, tenant.id, "Sales today?", None, now)
    await session.rollback()
    assert (await service.ask(session, tenant.id, "Sales today?", None, datetime(2027, 1, 1, 6, tzinfo=timezone.utc)))["left"] == 1


async def test_basic_and_the_switch(platform, session, make_merchant, make_brand, monkeypatch):  # noqa: F811
    basic = await _live(session, make_merchant, make_brand, autopaid=False)
    assert (await platform.post(ASK, json={"question": "Sales today?"}, headers=basic.headers)).status_code == 403
    pro = await _live(session, make_merchant, make_brand, plan="PRO", amount=149900, autopaid=False, reference="second")
    r = await platform.post(ASK, json={"question": "Sales today?"}, headers=pro.headers)
    assert r.status_code == 200 and r.json()["data"]["left"] == 99 and re.search(r"0 orders", r.json()["data"]["answer"])
    assert len((await platform.get(ASK, headers=pro.headers)).json()["data"]["questions"]) == 1
    monkeypatch.setattr(get_settings(), "feature_assistant", False)
    assert (await platform.post(ASK, json={"question": "Sales today?"}, headers=pro.headers)).status_code != 200
    assert await session.scalar(select(func.count(AssistantQuestion.id))) == 1
