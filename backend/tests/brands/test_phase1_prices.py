"""Phase 1B (22 Dec 2026): the new prices and limits, and no free trial: a store that has not
paid stays private with its dashboard open, no countdown and no trial emails, and paying
charges straight away for a period that starts when the store goes live."""

from __future__ import annotations

import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import func, select, text

from app.lifecycle.models import StoreSetup
from app.notifications.client_notices import queue_account_notices
from app.notifications.models import OutboxEmail
from app.stores.models import Store
from app.subscriptions.constants import PLAN_SETUP_DAYS
from app.subscriptions.models import BrandSubscription, PlanPayment, SubscriptionPlan
from app.subscriptions.payments import quote
from app.subscriptions.service import ensure_default_plans, lapsed
from tests.brands.test_launch_readiness import BILLING, FEE, _pay, _signed, rzp  # noqa: F401
from tests.brands.test_phase1_fixes import ADMIN, RESOLVE, _one
from tests.brands.test_publish_guard import PUBLISH, _signed_up

UTC = timezone.utc
MIGRATION = Path(__file__).parents[2] / "migrations/versions/b3d5f7a9c1e4_new_prices.py"


# ------------------------------------------------------------ prices and limits


async def test_the_new_public_price_list(platform, session):
    plans = {p["code"]: p for p in (await platform.get("/api/v1/plans")).json()["data"]}
    keys = ("monthly_price", "yearly_price", "setup_fee", "product_limit", "photo_limit", "monthly_order_limit", "staff_limit")

    assert {k: plans["BASIC"][k] for k in keys} == dict(zip(keys, (69900, 769900, 50000, 100, 3, 100, 1)))
    assert {k: plans["PRO"][k] for k in keys} == dict(zip(keys, (149900, 1649900, 50000, 1000, 6, 1000, 2)))
    assert plans["PRO"]["setup_fee"] + plans["PRO"]["monthly_price"] == 199900  # ₹1,999 to start
    assert (PLAN_SETUP_DAYS["BASIC"], PLAN_SETUP_DAYS["PRO"]) == (7, 7)


def _statements(name: str) -> list[str]:
    spec = importlib.util.spec_from_file_location("new_prices", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    ran: list[str] = []
    module.op = type("Op", (), {"execute": staticmethod(lambda sql: ran.append(str(sql)))})
    getattr(module, name)()
    return ran


async def test_the_price_migration_can_be_undone_and_keeps_prices_the_team_changed(session):
    await ensure_default_plans(session)
    old = {"BASIC": (768900, 50000, 50), "PRO": (1648900, 150000, 500)}
    for code, (yearly, setup, products) in old.items():
        plan = await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
        plan.yearly_price, plan.setup_fee, plan.product_limit = yearly, setup, products
        plan.razorpay_plan_id, plan.razorpay_yearly_plan_id = f"m_{code}", f"y_{code}"
    await session.flush()

    async def rows():
        found = (await session.execute(text(
            "SELECT code, yearly_price, setup_fee, product_limit, razorpay_plan_id, razorpay_yearly_plan_id"
            " FROM subscription_plans WHERE code IN ('BASIC', 'PRO') ORDER BY code"
        ))).all()  # fmt: skip
        return [tuple(r) for r in found]

    for sql in _statements("upgrade"):
        await session.execute(text(sql))
    # The monthly price did not change, so its Razorpay plan stays; the yearly one is made again.
    assert await rows() == [("BASIC", 769900, 50000, 100, "m_BASIC", None), ("PRO", 1649900, 50000, 1000, "m_PRO", None)]
    for sql in _statements("downgrade"):
        await session.execute(text(sql))
    assert [r[:4] for r in await rows()] == [("BASIC", *old["BASIC"]), ("PRO", *old["PRO"])]

    await session.execute(text("UPDATE subscription_plans SET yearly_price = 700000, product_limit = 75 WHERE code = 'BASIC'"))
    for sql in _statements("upgrade"):
        await session.execute(text(sql))
    assert (await rows())[0][1:4] == (700000, 50000, 75)
    await session.rollback()


@pytest.mark.parametrize("field,kept", [("monthly_price", "razorpay_yearly_plan_id"), ("yearly_price", "razorpay_plan_id")])
async def test_changing_a_price_in_super_admin_drops_only_that_razorpay_plan(platform, session, make_merchant, field, kept):
    admin = await make_merchant(f"{field}@p1b.example.com".replace("_", "-"), platform_admin=True)
    await ensure_default_plans(session)
    plan = await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == "GROWTH"))
    plan.razorpay_plan_id, plan.razorpay_yearly_plan_id = "plan_m", "plan_y"
    await session.commit()
    listed = next(p for p in (await platform.get(f"{ADMIN}/plans", headers=admin.headers)).json()["data"] if p["code"] == "GROWTH")

    saved = await platform.put(f"{ADMIN}/plans/GROWTH", json={**listed, field: listed[field] + 100}, headers=admin.headers)

    assert saved.status_code == 200, saved.text
    await session.refresh(plan)
    ids = {"razorpay_plan_id": plan.razorpay_plan_id, "razorpay_yearly_plan_id": plan.razorpay_yearly_plan_id}
    assert ids.pop(kept) is not None and list(ids.values()) == [None]


async def test_moving_from_basic_to_pro_has_no_setup_charge(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("up@p1b.example.com"), "Up Co", plan="BASIC")
    sub = await _one(session, BrandSubscription, brand)
    sub.setup_fee_paid_at = datetime.now(UTC)
    await session.commit()

    upgrade = (await platform.get(BILLING, headers=brand.headers)).json()["data"]["upgrade"]

    assert (upgrade["setup_fee"], upgrade["total"]) == (0, 149900)


async def test_raising_pros_setup_fee_never_charges_a_basic_store_the_difference(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("raised@p1b.example.com"), "Raised Co", plan="BASIC")
    sub = await _one(session, BrandSubscription, brand)
    sub.setup_fee_paid_at = datetime.now(UTC)
    pro = await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == "PRO"))
    pro.setup_fee = 150000
    await session.commit()

    moving = await quote(session, brand.id, "PRO", "monthly")
    sub.plan_id = pro.id
    await session.commit()
    renewing = await quote(session, brand.id, "PRO", "monthly")

    assert (moving.setup_fee, moving.total) == (0, 149900)
    assert (renewing.setup_fee, renewing.total) == (0, 149900)


# ------------------------------------------------------------ no free trial


async def _unpaid(session, make_merchant, make_brand, email, *, days_old=30):
    """Registered, never paid, long past what used to be the trial."""
    brand = await make_brand(await make_merchant(email), f"Unpaid {email.split('@')[0]}", plan="TRIAL")
    sub = await _one(session, BrandSubscription, brand)
    now = datetime.now(UTC)
    sub.current_period_start, sub.current_period_end = now - timedelta(days=days_old), now - timedelta(days=days_old - 7)
    await session.commit()
    return brand


async def test_an_unpaid_store_keeps_its_dashboard_with_no_countdown(platform, session, make_merchant, make_brand):
    brand = await _unpaid(session, make_merchant, make_brand, "open@p1b.example.com")

    data = (await platform.get(BILLING, headers=brand.headers)).json()["data"]

    assert (data["paused"], data["not_paid_yet"]) == (False, True)
    assert (data["trial_ends_at"], data["trial_days_left"]) == (None, None)
    assert data["next_payment"]["due_at"] is None


async def test_an_unpaid_store_is_never_open_to_shoppers(platform, session, make_merchant, make_brand):
    # Published during the old free trial: closed today, and it must not reopen.
    brand = await _unpaid(session, make_merchant, make_brand, "closed@p1b.example.com")
    store = await _one(session, Store, brand)
    store.published, store.published_at = True, datetime.now(UTC)
    await session.commit()

    response = await platform.get(RESOLVE, headers={"Host": f"{brand.subdomain}.localhost"})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "STORE_PAUSED"


async def test_an_owner_cannot_publish_before_paying(platform, session, make_merchant, make_brand):
    brand = await _unpaid(session, make_merchant, make_brand, "nopublish@p1b.example.com")

    refused = await platform.post(PUBLISH, json={"published": True}, headers=brand.headers)

    assert refused.status_code == 409 and "Choose a plan and pay" in refused.json()["message"]


async def test_a_store_the_team_makes_live_unpaid_is_open_and_stays_open(platform, session, make_merchant, make_brand):
    admin = await make_merchant("ops-open@p1b.example.com", platform_admin=True)
    brand = await _unpaid(session, make_merchant, make_brand, "teamopen@p1b.example.com")

    live = await platform.post(f"{ADMIN}/clients/{brand.id}/live", json={"confirm_unpaid": True}, headers=admin.headers)
    response = await platform.get(RESOLVE, headers={"Host": f"{brand.subdomain}.localhost"})

    assert live.status_code == 200, live.text
    assert response.status_code == 200, response.text
    assert lapsed(await _one(session, BrandSubscription, brand)) is False


async def test_an_unpaid_store_gets_no_trial_or_pause_emails(session, make_merchant, make_brand):
    brand = await _unpaid(session, make_merchant, make_brand, "quiet@p1b.example.com", days_old=8)
    sub = await _one(session, BrandSubscription, brand)
    for days in (-2, 0, 1, 3, 6):
        await queue_account_notices(session, now=sub.current_period_end + timedelta(days=days, hours=1))

    kinds = ("trial-ending", "payment-overdue", "renewal-due")
    assert await session.scalar(select(func.count()).select_from(OutboxEmail).where(OutboxEmail.kind.in_(kinds))) == 0


@pytest.mark.parametrize("plan,total", [("BASIC", 119900), ("PRO", 199900)])
async def test_paying_from_billing_charges_now_and_the_period_waits_for_the_live_date(
    platform, session, make_merchant, make_brand, rzp, plan, total  # noqa: F811
):
    """A store the team set up, with no sign-up form: its owner pays setup + first month from Plan & billing."""
    admin = await make_merchant(f"ops-{plan.lower()}@p1b.example.com", platform_admin=True)
    brand = await make_brand(await make_merchant(f"pay-{plan.lower()}@p1b.example.com"), f"Pay {plan}", plan="TRIAL")
    assert await _one(session, StoreSetup, brand) is None  # nothing has opened its progress page yet

    if plan == "PRO":
        started = await platform.post(f"{FEE}/checkout", json={"plan_code": plan, "billing_period": "monthly"}, headers=brand.headers)
    else:
        started = await platform.post(f"{BILLING}/checkout", json={"plan_code": plan, "billing_period": "monthly"}, headers=brand.headers)
    assert started.status_code == 200, started.text
    data = started.json()["data"]
    assert data.get("order_id") and data["amount"] == total  # one payment today, not a subscription dated from today
    _pay(rzp, data["order_id"], f"pay_now_{plan}")
    done = await platform.post(f"{FEE}/confirm", json=_signed(data["order_id"], f"pay_now_{plan}"), headers=brand.headers)
    assert done.status_code == 200, done.text
    assert (await _one(session, PlanPayment, brand)).awaiting_go_live is True

    assert (await platform.post(f"{ADMIN}/clients/{brand.id}/live", json={}, headers=admin.headers)).status_code == 200
    sub, setup = await _one(session, BrandSubscription, brand), await _one(session, StoreSetup, brand)
    assert (sub.status, sub.current_period_start.date()) == ("ACTIVE", setup.live_at.date())


async def test_nothing_to_cancel_before_paying(platform, session, make_merchant, make_brand):
    brand = await _unpaid(session, make_merchant, make_brand, "cancel@p1b.example.com")

    response = await platform.post(f"{BILLING}/cancel", headers=brand.headers)

    assert response.status_code == 409 and "Nothing has been paid" in response.json()["message"]


async def test_the_team_sees_unpaid_stores_as_not_paid_yet(platform, session, make_merchant, make_brand):
    admin = await make_merchant("ops-usage@p1b.example.com", platform_admin=True)
    brand = await _unpaid(session, make_merchant, make_brand, "stage@p1b.example.com")

    rows = (await platform.get(f"{ADMIN}/usage", headers=admin.headers)).json()["data"]
    client = (await platform.get(f"{ADMIN}/clients/{brand.id}", headers=admin.headers)).json()["data"]

    assert next(r["stage"] for r in rows if r["brand_id"] == str(brand.id)) == "not paid yet"
    assert (client["paused"], client["next_payment_at"], client["pause_on"]) == (False, None, None)


async def test_the_trial_length_is_no_longer_needed_to_save_the_plan_tax(platform, make_merchant):
    admin = await make_merchant("ops-tax@p1b.example.com", platform_admin=True)

    saved = await platform.put(f"{ADMIN}/settings", json={"plan_tax_percent": "0"}, headers=admin.headers)

    assert saved.status_code == 200, saved.text


async def test_a_signed_up_store_still_waiting_is_private_with_its_preview(platform, session, make_merchant, make_brand):
    brand = await _signed_up(platform, make_merchant, make_brand, "waiting@p1b.example.com", "SUBMITTED")
    host = {"Host": f"{brand.subdomain}.localhost"}

    url = (await platform.get("/api/v1/brand/lifecycle", headers=brand.headers)).json()["data"]["preview_url"]

    assert (await platform.get(RESOLVE, headers=host)).status_code == 404
    assert (await platform.get(RESOLVE, headers={**host, "X-Store-Preview": url.split("preview=")[1]})).status_code == 200
