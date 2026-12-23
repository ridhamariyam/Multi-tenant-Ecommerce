"""Phase 2, steps 4 to 7: the client fills in details, reviews, pays, and their store is ready to build. Razorpay faked."""

from __future__ import annotations

import io
from datetime import date, datetime, timedelta, timezone

import pytest
from PIL import Image
from sqlalchemy import func, select, update

from app.charges.models import ChargeOrder, StoreAddon
from app.charges.service import reconcile
from app.client_links import policies
from app.client_links.models import ClientLink, CustomRequest
from app.lifecycle import service as lifecycle
from app.lifecycle.models import Salesperson, StoreSetup, TeamNotification
from app.merchants.models import MerchantAccount
from app.notifications.models import OutboxEmail
from app.onboarding.models import StoreApplication
from app.partners.models import CustomerAttribution, LedgerEntry
from app.stores.models import Store
from app.subscriptions.constants import Feature
from app.subscriptions.entitlements import get_entitlements, is_basic
from app.subscriptions.models import BrandSubscription, CustomPlanTerms, PlanPayment
from app.tenants.models import Tenant
from tests.brands.test_client_links import (  # noqa: F401  (a fixture)
    ADMIN,
    PARTNER,
    PUBLIC,
    _create,
    _token,
    admin,
)
from tests.brands.test_partners import _h, _partner, _rules
from tests.brands.test_setup_fee_online import (  # noqa: F401  (a fixture)
    _pay,
    _signed,
    _webhook,
    razorpay,
)

REQUESTS = "/api/v1/platform/admin/custom-requests"
CLIENTS = "/api/v1/platform/admin/clients"
PHOTO = "https://files.example/p.png"
ANSWERS = {
    "shop": {"town": "Kochi"},
    "look": {"logo_url": PHOTO, "color": "#112233", "about": "Silks since 1990"},
    "catalogue": {"categories": ["Sarees"], "products": [{"name": f"Saree {n}", "price": 900, "photo_url": PHOTO, "category": "Sarees"} for n in range(3)]},
    "delivery": {"area": "All of India", "charge": 50, "days": "3-5 days", "cod": True, "returns": "No returns", "address": "MG Road, Kochi"},
}
QUOTE = {"setup_price": 999900, "upfront_price": 500000, "monthly_price": 59900, "yearly_price": 659900, "days": 20, "included": "Booking page\nPro features", "not_included": "Photos"}


def png_bytes() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (4, 4)).save(out, "PNG")
    return out.getvalue()


async def _post(platform, path, link, expect=200, **body):
    r = await platform.post(f"{PUBLIC}/{path}", json={"token": _token(link), **body})
    assert r.status_code == expect, r.text
    return r.json().get("data") or r.json()


async def _filled(platform, headers, email="asha@silks.example", **extra):
    link = await _create(platform, headers, **extra)
    view = await _post(platform, "save", link, answers=ANSWERS, email=email)
    assert view["missing"] == []
    return link


async def _checkout(platform, link, expect=200):
    return await _post(platform, "pay", link, expect=expect, policies=policies.VERSIONS)


async def _paid(platform, razorpay, link, payment_id="pay_join"):  # noqa: F811
    order = await _checkout(platform, link)
    r = await _webhook(platform, _pay(razorpay, order["order_id"], payment_id), f"evt_{payment_id}")
    assert r.status_code == 200, r.text
    return order


async def _store(session, name="Asha Silks"):
    session.expire_all()
    return await session.scalar(select(Tenant).where(Tenant.name == name))


# -------------------------------------------------------------- the details


async def test_autosave_and_changing_the_level(platform, session, admin):  # noqa: F811
    link = await _create(platform, admin)
    view = await _post(platform, "open", link)
    assert "You: enter your email" in view["missing"] and len(view["missing"]) > 5
    assert view["included"] and view["build_days"] == 7 and view["refund_terms"] == list(policies.REFUND)
    view = await _post(platform, "save", link, answers={"look": ANSWERS["look"]})
    view = await _post(platform, "save", link, answers={"delivery": ANSWERS["delivery"]}, level="premium", own_domain=True)
    assert view["answers"]["look"]["about"] == "Silks since 1990"  # the earlier step is still there
    assert view["quote"]["total"] == 119900 + 70000 + 49900
    assert (await platform.get(ADMIN, headers=admin)).json()["data"][0]["status"] == "opened"
    await _post(platform, "save", link, answers={"catalogue": ANSWERS["catalogue"]}, email="Asha@Silks.example")
    row = (await platform.get(ADMIN, headers=admin)).json()["data"][0]
    assert (row["status"], row["email"]) == ("details", "asha@silks.example")


@pytest.mark.parametrize("extra", [{"plan_code": "PRO"}, {"total": 1}, {"billing_period": "yearly"}])
async def test_a_client_cannot_send_a_plan_or_price(platform, admin, extra):  # noqa: F811
    link = await _create(platform, admin)
    await _post(platform, "save", link, expect=422, **extra)


async def test_refused_details(platform, admin):  # noqa: F811
    link = await _create(platform, admin)
    await _post(platform, "save", link, expect=400, answers={"plan": {"x": 1}})
    await _post(platform, "save", link, expect=400, level="swell")
    await _post(platform, "save", link, expect=400, answers={"look": {"about": "x" * 70_000}})
    await platform.post(f"{ADMIN}/{link['id']}/cancel", headers=admin)
    await _post(platform, "save", link, expect=409, answers={})
    await _checkout(platform, link, expect=409)


async def test_pictures(platform, admin):  # noqa: F811
    link = await _create(platform, admin)
    files = {"file": ("logo.png", png_bytes(), "image/png")}
    r = await platform.post(f"{PUBLIC}/picture", data={"token": _token(link)}, files=files)
    assert r.status_code == 201 and r.json()["data"]["url"]
    assert (await platform.post(f"{PUBLIC}/picture", data={"token": "x" * 43}, files=files)).status_code == 404
    r = await platform.post(f"{PUBLIC}/picture", data={"token": _token(link)}, files={"file": ("a.png", b"<script>", "image/png")})
    assert r.status_code == 400


# ------------------------------------------------------- review and payment


async def test_paying_needs_the_details_and_the_policies(platform, session, admin, razorpay):  # noqa: F811
    link = await _create(platform, admin)
    await _checkout(platform, link, expect=400)
    link = await _filled(platform, admin, confirm_duplicate=True)
    await _post(platform, "pay", link, expect=409, policies={**policies.VERSIONS, "terms": "2020-01-01"})
    assert razorpay["orders"] == {}
    order = await _checkout(platform, link)
    assert order["amount"] == 119900
    row = await session.scalar(select(ClientLink).where(ClientLink.id == link["id"]))
    assert row.accepted_policies == policies.VERSIONS and row.accepted_at is not None


async def test_paid_through_the_webhook_makes_the_store(platform, session, admin, razorpay):  # noqa: F811
    link = await _filled(platform, admin, level="premium", own_domain=True)
    order = await _checkout(platform, link)
    assert await _store(session) is None and (await _post(platform, "open", link))["state"] == "active"  # not before the money
    payment = _pay(razorpay, order["order_id"], "pay_1")
    assert (await _webhook(platform, payment, "evt_1")).status_code == 200
    tenant = await _store(session)
    rows = (await session.scalars(select(PlanPayment).where(PlanPayment.tenant_id == tenant.id))).all()
    assert {(p.kind, p.amount) for p in rows} == {("plan", 119900), ("template", 70000), ("domain_service", 49900)}
    plan = next(p for p in rows if p.kind == "plan")
    assert (plan.setup_fee_amount, plan.subscription_amount, plan.awaiting_go_live) == (50000, 69900, True)
    assert sum(p.amount for p in rows) == order["amount"]
    addons = {a.key: a.detail for a in (await session.scalars(select(StoreAddon).where(StoreAddon.tenant_id == tenant.id))).all()}
    assert addons == {"own_domain": None, "template": "premium"}
    ent = await get_entitlements(session, tenant.id)
    assert ent.has(Feature.CUSTOM_DOMAINS) and not ent.has(Feature.TEAM_ROLES) and await is_basic(session, tenant.id)
    store = await session.scalar(select(Store).where(Store.tenant_id == tenant.id))
    assert (store.subdomain, store.published) == ("asha-silks", False)
    application = await session.scalar(select(StoreApplication).where(StoreApplication.tenant_id == tenant.id))
    assert (application.status, application.answers["look"]["about"]) == ("SUBMITTED", "Silks since 1990")

    client = (await platform.get(f"{CLIENTS}/{tenant.id}", headers=admin)).json()["data"]
    assert client["setup"]["stage_label"] == "Ready to build" and client["from_link"]["level"] == "Premium"
    assert client["from_link"]["accepted_policies"] == policies.VERSIONS
    paid_on = datetime.fromtimestamp(payment["created_at"], lifecycle.IST).date()
    assert client["setup"]["timeline"]["expected_live"] == str(paid_on + timedelta(days=7))
    started = (await platform.post(f"{CLIENTS}/{tenant.id}/start-building", headers=admin)).json()["data"]
    assert started["setup"]["stage_label"] == "In setup"
    assert await session.scalar(select(func.count()).where(TeamNotification.kind == "new_client")) == 1

    mail = {m.kind: m for m in (await session.scalars(select(OutboxEmail).where(OutboxEmail.to_address == "asha@silks.example"))).all()}
    assert "reset-password?token=" in mail["merchant-invite"].text_body and "₹2,398" in mail["payment-received"].text_body
    view = await _post(platform, "open", link)
    assert (view["state"], view["sign_in_email"], view["quote"]) == ("paid", "as***@silks.example", None)
    assert "token=" not in str(view)  # whoever made the link can open it too, so it never shows the password link


async def test_the_same_payment_twice_and_a_second_payment(platform, session, admin, razorpay):  # noqa: F811
    link = await _filled(platform, admin)
    first = await _checkout(platform, link)
    assert (await _checkout(platform, link))["order_id"] == first["order_id"]  # Pay pressed twice
    await _post(platform, "save", link, level="classic")
    second = await _checkout(platform, link)
    assert second["order_id"] != first["order_id"] and second["amount"] == 169900
    payment = _pay(razorpay, second["order_id"], "pay_a")
    for event in ("evt_a", "evt_a", "evt_b"):
        assert (await _webhook(platform, payment, event)).status_code == 200
    # The older order, still open in another tab, is paid as well: kept for a refund, no second store.
    assert (await _webhook(platform, _pay(razorpay, first["order_id"], "pay_b"), "evt_c")).status_code == 200
    session.expire_all()
    assert await session.scalar(select(func.count()).select_from(Tenant).where(Tenant.name == "Asha Silks")) == 1
    assert sorted((await session.scalars(select(ChargeOrder.status))).all()) == ["DUPLICATE", "PAID"]
    assert await session.scalar(select(func.count()).where(TeamNotification.kind == "payment_problem")) == 1
    await _checkout(platform, link, expect=409)


@pytest.mark.parametrize("change", [{"amount": 100}, {"status": "authorized"}])
async def test_a_wrong_payment_registers_nobody(platform, session, admin, razorpay, change):  # noqa: F811
    link = await _filled(platform, admin)
    order = await _checkout(platform, link)
    await _webhook(platform, _pay(razorpay, order["order_id"], "pay_bad", **change), "evt_bad")
    assert await _store(session) is None
    assert (await _post(platform, "open", link))["state"] == "active"


async def test_a_lost_webhook_is_found_by_the_regular_check(platform, session, admin, razorpay):  # noqa: F811
    link = await _filled(platform, admin)
    order = await _checkout(platform, link)
    _pay(razorpay, order["order_id"], "pay_lost")
    await session.execute(update(ChargeOrder).values(created_at=datetime.now(timezone.utc) - timedelta(minutes=10)))
    await session.commit()
    assert (await reconcile(session))["applied"] == 1
    assert await _store(session) is not None
    assert (await _post(platform, "open", link))["state"] == "paid"


async def test_an_email_with_an_account_keeps_its_password(platform, session, admin, razorpay, make_merchant):  # noqa: F811
    owner = await make_merchant("asha@silks.example")
    before, owner_id = owner.account.password_hash, owner.account.id
    link = await _filled(platform, admin)
    await _paid(platform, razorpay, link)
    session.expire_all()
    account = await session.scalar(select(MerchantAccount).where(MerchantAccount.email == "asha@silks.example"))
    assert (account.id, account.password_hash) == (owner_id, before)
    assert (await _store(session)).owner_account_id == owner_id
    assert await session.scalar(select(func.count()).where(OutboxEmail.kind == "merchant-invite")) == 0


async def test_taken_and_reserved_addresses(platform, session, admin, razorpay, make_merchant, make_brand):  # noqa: F811
    await _paid(platform, razorpay, await _filled(platform, admin, shop_name="Admin"), "pay_x")
    await _paid(platform, razorpay, await _filled(platform, admin, shop_name="Admin", confirm_duplicate=True), "pay_y")
    addresses = set((await session.scalars(select(Store.subdomain).where(Store.name == "Admin"))).all())
    assert len(addresses) == 2 and "admin" not in addresses


# --------------------------------------------------------- who found them


async def test_a_partners_client_is_recorded_and_earns_nothing(platform, session, admin, razorpay):  # noqa: F811
    await _rules(session)
    archa = await _partner(session, "Archa")
    archa.can_create_links = True
    await session.commit()
    archa_id = archa.id
    link = await _create(platform, _h(archa), base=PARTNER)
    await _post(platform, "save", link, answers=ANSWERS, email="asha@silks.example")
    await _paid(platform, razorpay, link)
    tenant = await _store(session)
    assert await session.scalar(select(CustomerAttribution.partner_id).where(CustomerAttribution.tenant_id == tenant.id)) == archa_id
    setup = await session.scalar(select(StoreSetup).where(StoreSetup.tenant_id == tenant.id))
    assert setup.commission_on_hold is True
    assert await session.scalar(select(func.count()).select_from(LedgerEntry)) == 0
    client = (await platform.get(f"{CLIENTS}/{setup.tenant_id}", headers=admin)).json()["data"]
    assert (client["from_link"]["found_by"], client["from_link"]["commission"]) == ("Archa", "Commission to be decided")


async def test_a_salespersons_client(platform, session, admin, razorpay):  # noqa: F811
    person = Salesperson(name="Archa")
    session.add(person)
    await session.commit()
    person_id = person.id
    link = await _filled(platform, admin, found_by="salesperson", person_id=str(person_id))
    await _paid(platform, razorpay, link)
    setup = await session.scalar(select(StoreSetup).where(StoreSetup.salesperson_id == person_id))
    assert setup.commission_on_hold is True


# --------------------------------------------------- the build, day by day


def _setup(**extra) -> StoreSetup:
    start = datetime(2027, 1, 1, 10, tzinfo=lifecycle.IST)
    return StoreSetup(**{"stage": "IN_SETUP", "setup_started_at": start, "setup_deadline": date(2027, 1, 8), **extra})


def test_the_seven_days():
    plan = lifecycle.timeline(_setup(), today=date(2027, 1, 2))
    days = [(str(s["from"])[8:], str(s["to"])[8:], s["state"]) for s in plan["steps"]]
    assert days == [("02", "05", "now"), ("06", "06", "next"), ("07", "07", "next"), ("08", "08", "next")]
    assert plan["ready_to_build"] and str(plan["expected_live"]) == "2027-01-08"


@pytest.mark.parametrize("today, live, late", [(5, 8, 0), (6, 8, 0), (9, 11, 3)])
def test_a_late_client_moves_the_live_date(today, live, late):
    setup = _setup(stage="REVIEW", review_at=datetime(2027, 1, 5, 20, tzinfo=lifecycle.IST))
    plan = lifecycle.timeline(setup, today=date(2027, 1, today))
    assert (plan["expected_live"], plan["late_days"], plan["waiting_for_client"]) == (date(2027, 1, live), late, True)


async def test_answering_the_preview_keeps_the_moved_date(platform, session, admin, make_merchant, make_brand):  # noqa: F811
    brand = await make_brand(await make_merchant("one@shops.example"), "Shop One")
    assert (await platform.post("/api/v1/brand/approve-preview", headers=brand.headers)).status_code == 409
    today = datetime.now(lifecycle.IST).date()
    setup = await lifecycle.get_setup(session, brand.id)
    setup.stage, setup.setup_started_at = "REVIEW", datetime.now(timezone.utc) - timedelta(days=8)
    setup.setup_deadline, setup.review_at = today, datetime.now(timezone.utc) - timedelta(days=4)
    await session.commit()
    r = await platform.post("/api/v1/brand/approve-preview", headers=brand.headers)
    plan = r.json()["data"]["timeline"]
    assert (plan["approved"], plan["late_days"], plan["expected_live"]) == (True, 0, str(today + timedelta(days=3)))
    await platform.post("/api/v1/brand/approve-preview", headers=brand.headers)  # pressed twice: the date stays
    session.expire_all()
    assert (await lifecycle.get_setup(session, brand.id)).setup_deadline == today + timedelta(days=3)
    assert await session.scalar(select(func.count()).where(TeamNotification.kind == "preview_approved")) == 1


# ------------------------------------------------------------ Custom quotes


async def test_ask_question_answer_quote(platform, session, admin):  # noqa: F811
    archa = await _partner(session, "Archa")
    mine = "/api/v1/partner/custom-requests"
    ask = {"client_name": "Asha", "need": "Booking page", "problem": "Calls all day", "budget": "10,000"}
    assert (await platform.post(mine, json=ask, headers=_h(archa))).status_code == 403
    archa.can_create_links = True
    await session.commit()
    row = (await platform.post(mine, json=ask, headers=_h(archa))).json()["data"]
    assert row["state"] == "asked"
    assert (await platform.post(mine, json={**ask, "setup_price": 1}, headers=_h(archa))).status_code == 422  # never a price
    for path, body in (("quote", QUOTE), ("reply", {"question": "x" * 5})):
        method = platform.put if path == "quote" else platform.post
        assert (await method(f"{REQUESTS}/{row['id']}/{path}", json=body, headers=_h(archa))).status_code in (401, 403)
    await platform.post(f"{REQUESTS}/{row['id']}/reply", json={"question": "How many slots a day?"}, headers=admin)
    assert (await platform.post(f"{mine}/{row['id']}/answer", json={"text": "Twenty"}, headers=_h(archa))).json()["data"]["state"] == "asked"
    assert (await platform.put(f"{REQUESTS}/{row['id']}/quote", json={**QUOTE, "upfront_price": 2_000_000}, headers=admin)).status_code == 400
    assert (await platform.put(f"{REQUESTS}/{row['id']}/quote", json={**QUOTE, "monthly_price": 0, "yearly_price": None}, headers=admin)).status_code == 400
    quoted = (await platform.put(f"{REQUESTS}/{row['id']}/quote", json=QUOTE, headers=admin)).json()["data"]
    days = datetime.fromisoformat(quoted["valid_until"]) - datetime.now(timezone.utc)
    assert quoted["state"] == "quoted" and timedelta(days=14, hours=23) < days <= timedelta(days=15)
    link = await _create(platform, _h(archa), base=PARTNER, plan_code="CUSTOM", custom_request_id=row["id"])
    assert (link["quote"]["total"], link["quote"]["then"], link["quote"]["due_before_live"]) == (559900, 59900, 499900)
    other = await _partner(session, "Other")
    other.can_create_links = True
    await session.commit()
    await _create(platform, _h(other), base=PARTNER, plan_code="CUSTOM", custom_request_id=row["id"], expect=404)
    await _create(platform, _h(archa), base=PARTNER, plan_code="CUSTOM", expect=400, whatsapp="9847000001")


async def test_a_quote_runs_out(platform, session, admin):  # noqa: F811
    row = (await platform.post(REQUESTS, json={"client_name": "Asha", "need": "Booking page"}, headers=admin)).json()["data"]
    await _create(platform, admin, plan_code="CUSTOM", custom_request_id=row["id"], expect=409)  # no price yet
    await platform.put(f"{REQUESTS}/{row['id']}/quote", json=QUOTE, headers=admin)
    await session.execute(update(CustomRequest).values(valid_until=datetime.now(timezone.utc) + timedelta(days=2)))
    await session.commit()
    link = await _create(platform, admin, plan_code="CUSTOM", custom_request_id=row["id"])
    assert datetime.fromisoformat(link["expires_at"]) < datetime.now(timezone.utc) + timedelta(days=2, minutes=1)
    await session.execute(update(CustomRequest).values(valid_until=datetime.now(timezone.utc) - timedelta(minutes=1)))
    await session.commit()
    assert (await platform.post(f"{ADMIN}/{link['id']}/renew", headers=admin)).status_code == 409


async def test_custom_pays_the_rest_before_going_live(platform, session, admin, razorpay, make_merchant):  # noqa: F811
    owner = await make_merchant("asha@silks.example")
    row = (await platform.post(REQUESTS, json={"client_name": "Asha", "need": "Booking page"}, headers=admin)).json()["data"]
    await platform.put(f"{REQUESTS}/{row['id']}/quote", json=QUOTE, headers=admin)
    link = await _filled(platform, admin, plan_code="CUSTOM", custom_request_id=row["id"])
    view = await _post(platform, "open", link)
    assert view["included"] == ["Booking page", "Pro features"] and view["not_included"] == "Photos" and view["levels"] == []
    order = await _paid(platform, razorpay, link)
    assert order["amount"] == 559900
    tenant_id = (await _store(session)).id
    terms = await session.scalar(select(CustomPlanTerms).where(CustomPlanTerms.tenant_id == tenant_id))
    assert (terms.monthly_price, terms.setup_fee, terms.product_limit) == (59900, 999900, 1000)
    client = (await platform.get(f"{CLIENTS}/{tenant_id}", headers=admin)).json()["data"]
    assert (client["plan_code"], client["build_balance"]) == ("CUSTOM", 499900)
    live = f"{CLIENTS}/{tenant_id}/live"
    r = await platform.post(live, json={"confirm_unpaid": True}, headers=admin)
    assert r.status_code == 409 and "₹4,999" in r.json()["message"]

    token = (await platform.post(f"/api/v1/brands/{tenant_id}/switch", headers=owner.headers)).json()["data"]
    headers = {"Authorization": f"Bearer {token['access_token']}"}
    assert (await platform.get("/api/v1/brand/lifecycle", headers=headers)).json()["data"]["build_balance"] == 499900
    rest = (await platform.post("/api/v1/brand/charges/build", headers=headers)).json()["data"]
    assert rest["amount"] == 499900
    payment = _pay(razorpay, rest["order_id"], "pay_rest")
    assert (await platform.post("/api/v1/brand/charges/confirm", json={**_signed(rest["order_id"], "pay_rest"), "razorpay_signature": "bad"}, headers=headers)).status_code == 400
    assert (await platform.post("/api/v1/brand/charges/confirm", json=_signed(rest["order_id"], "pay_rest"), headers=headers)).status_code == 200
    await _webhook(platform, payment, "evt_rest")  # arrives after the browser: nothing twice
    session.expire_all()
    assert await session.scalar(select(func.sum(PlanPayment.setup_fee_amount)).where(PlanPayment.tenant_id == tenant_id)) == 999900
    assert (await platform.post("/api/v1/brand/charges/build", headers=headers)).status_code == 409
    assert (await platform.post(live, headers=admin)).status_code == 200
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id))
    await session.refresh(sub)
    assert sub.status == "ACTIVE"
