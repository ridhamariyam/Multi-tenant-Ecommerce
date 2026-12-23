"""Phase 3: own domain and template levels bought from the dashboard, private templates, domain expiry, extras in client links."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, update

from app.charges.models import StoreAddon
from app.charges.service import reconcile
from app.core.config import get_settings
from app.lifecycle.models import TeamNotification
from app.notifications.email import CLIENT_KINDS
from app.notifications.models import OutboxEmail
from app.stores import expiry
from app.subscriptions import extras
from app.subscriptions.constants import Feature
from app.subscriptions.entitlements import get_entitlements, is_basic
from app.subscriptions.models import BrandSubscription, PlanPayment
from app.subscriptions.payments import quote
from app.tenants.models import TenantDomain
from tests.brands.test_billing import BILLING, RESOLVE, at
from tests.brands.test_client_join import _filled, _paid, _post, _store
from tests.brands.test_client_links import ADMIN, _create, admin  # noqa: F401  (a fixture)
from tests.brands.test_plan_changes import _store as _live
from tests.brands.test_setup_fee_online import (  # noqa: F401  (a fixture)
    _pay,
    _signed,
    _webhook,
    razorpay,
)

CHARGES = "/api/v1/brand/charges"
PLATFORM = "/api/v1/platform/admin"
NOW = datetime(2026, 12, 23, 6, tzinfo=timezone.utc)


async def _buy(platform, brand, what, expect=200, **body):
    r = await platform.post(f"{CHARGES}/{what}", json=body or None, headers=brand.headers)
    assert r.status_code == expect, r.text
    return r.json()["data"] if expect == 200 else r.json()["message"]


async def _once(platform, brand):
    return (await platform.get(BILLING, headers=brand.headers)).json()["data"]["once"]


async def _kinds(session, brand):
    session.expire_all()
    rows = (await session.scalars(select(PlanPayment).where(PlanPayment.tenant_id == brand.id, PlanPayment.kind != "plan"))).all()
    return [(p.kind, p.amount) for p in rows]


# ------------------------------------------------------------ bought once


async def test_basic_pays_once_to_connect_a_domain(platform, session, make_merchant, make_brand, razorpay):  # noqa: F811
    brand = await _live(session, make_merchant, make_brand, autopaid=False)
    offer = await _once(platform, brand)
    assert offer["domain"]["price"] == 49900 and not offer["domain"]["included"] and "every renewal" in offer["domain"]["note"]
    refused = await platform.post("/api/v1/brand/domains", json={"domain": "myshop.example"}, headers=brand.headers)
    assert refused.status_code == 403
    order = await _buy(platform, brand, "domain")
    assert order["amount"] == 49900
    assert not (await get_entitlements(session, brand.id)).has(Feature.CUSTOM_DOMAINS)  # not before it is paid
    _pay(razorpay, order["order_id"], "pay_dom")
    body = _signed(order["order_id"], "pay_dom")
    for _ in range(2):  # the browser twice, then Razorpay's message
        assert (await platform.post(f"{CHARGES}/confirm", json=body, headers=brand.headers)).status_code == 200
    await _webhook(platform, razorpay["payments"]["pay_dom"], "evt_dom")
    assert await _kinds(session, brand) == [("domain_service", 49900)]
    assert (await _once(platform, brand))["domain"]["included"] is True and await is_basic(session, brand.id)
    added = await platform.post("/api/v1/brand/domains", json={"domain": "myshop.example"}, headers=brand.headers)
    assert added.status_code == 201, added.text
    assert "already" in await _buy(platform, brand, "domain", expect=409)
    # It is not Basic's one extra, and the plan costs the same.
    assert (await platform.post(f"{BILLING}/change/preview", json={"extras": {"staff_login": 1}}, headers=brand.headers)).status_code == 200
    assert (await quote(session, brand.id, "BASIC", "monthly")).total == 69900


async def test_pro_connects_a_domain_free(platform, session, make_merchant, make_brand, razorpay):  # noqa: F811
    brand = await _live(session, make_merchant, make_brand, plan="PRO", amount=149900, autopaid=False)
    assert (await _once(platform, brand))["domain"]["included"] is True
    await _buy(platform, brand, "domain", expect=409)


async def test_a_template_level_is_paid_once(platform, session, admin, make_merchant, make_brand, razorpay):  # noqa: F811
    brand = await _live(session, make_merchant, make_brand, autopaid=False)
    offer = await _once(platform, brand)
    assert (offer["level"], [(o["key"], o["amount"]) for o in offer["levels"]]) == ("default", [("classic", 50000), ("premium", 70000), ("pro", 100000)])
    await _buy(platform, brand, "template", expect=400, level="swell")
    assert (await platform.post(f"{CHARGES}/template", json={"level": "pro", "price": 1}, headers=brand.headers)).status_code == 422
    order = await _buy(platform, brand, "template", level="premium")
    _pay(razorpay, order["order_id"], "pay_tpl")
    await reconcile(session, now=datetime.now(timezone.utc) + timedelta(minutes=6))  # the browser closed and no message came
    assert await _kinds(session, brand) == [("template", 70000)]
    offer = await _once(platform, brand)
    assert (offer["level"], [o["key"] for o in offer["levels"]]) == ("premium", ["pro"])
    client = (await platform.get(f"{PLATFORM}/clients/{brand.id}", headers=admin)).json()["data"]
    assert client["addons"] == [{"name": "Premium template", "quantity": 1, "until": None}] and client["domains"] == []
    note = await session.scalar(select(TeamNotification).where(TeamNotification.tenant_id == brand.id, TeamNotification.kind == "purchase"))
    assert "Premium template" in note.title


async def test_purchases_need_a_paid_plan_and_the_switch(platform, session, make_merchant, make_brand, monkeypatch, razorpay):  # noqa: F811
    unpaid = await make_brand(await make_merchant("unpaid@buy.example.com"), "Unpaid Buy", plan="TRIAL")
    assert "pay for your plan first" in await _buy(platform, unpaid, "domain", expect=409)
    brand = await _live(session, make_merchant, make_brand, autopaid=False)
    monkeypatch.setattr(get_settings(), "feature_paid_extras", False)
    await _buy(platform, brand, "domain", expect=403)
    assert await _once(platform, brand) is None


async def test_one_store_cannot_confirm_anothers_payment(platform, session, make_merchant, make_brand, razorpay):  # noqa: F811
    a = await _live(session, make_merchant, make_brand, autopaid=False)
    b = await _live(session, make_merchant, make_brand, autopaid=False, left=10, reference="second")
    order = await _buy(platform, a, "domain")
    _pay(razorpay, order["order_id"], "pay_a")
    body = _signed(order["order_id"], "pay_a")
    assert (await platform.post(f"{CHARGES}/confirm", json=body, headers=b.headers)).status_code == 400
    assert not (await get_entitlements(session, b.id)).has(Feature.CUSTOM_DOMAINS)


# -------------------------------------------------- built privately, then switched


async def test_a_new_template_is_private_until_switched(platform, session, admin, make_merchant, make_brand):  # noqa: F811
    brand = await _live(session, make_merchant, make_brand, autopaid=False)
    url = f"{PLATFORM}/brands/{brand.id}/private-template"

    async def seen(**headers):
        data = (await platform.get(RESOLVE, headers={**at(brand), **headers})).json()["data"]
        return data["store"]["theme"], data["theme"]["template"], data["preview"]

    before = await seen()
    assert (await platform.put(url, json={"template": "sol"}, headers=brand.owner.headers)).status_code == 403
    r = await platform.put(url, json={"template": "sol"}, headers=admin)
    assert r.status_code == 200, r.text
    token = r.json()["data"]["preview_url"].split("preview=")[1]
    assert await seen() == before and before[2] is False  # shoppers see no change
    assert await seen(**{"X-Store-Preview": token}) == ("sol", "sol", True)
    assert await seen(**{"X-Store-Preview": "0" * 32 + token[32:]}) == before
    r = await platform.post(f"{url}/switch", headers=admin)
    assert r.status_code == 200 and r.json()["data"]["template"] is None
    assert await seen() == ("sol", "sol", False)
    assert (await platform.post(f"{url}/switch", headers=admin)).status_code == 409


# ------------------------------------------------------------- domain expiry


@pytest.fixture
def registry(monkeypatch):
    dates: dict[str, datetime] = {}

    async def look_up(domain):
        dates["asked"] = dates.get("asked", 0) + 1
        return dates.get(domain)

    monkeypatch.setattr(expiry, "look_up", look_up)
    return dates


async def _domain(session, brand, name):
    session.add(TenantDomain(tenant_id=brand.id, domain=name, is_primary=True))
    await session.commit()


async def _mails(session, brand):
    session.expire_all()
    rows = await session.scalars(select(OutboxEmail).where(OutboxEmail.tenant_id == brand.id, OutboxEmail.kind == "domain-expiry").order_by(OutboxEmail.created_at))
    return [m.subject for m in rows]


async def test_reminders_30_7_1_and_the_day(platform, session, make_merchant, make_brand, registry):
    brand = await _live(session, make_merchant, make_brand, autopaid=False)
    await _domain(session, brand, "asha.example")
    ends = registry["asha.example"] = NOW + timedelta(days=45)
    for days_before in (45, 30, 30, 20, 7, 3, 1, 0, -1, -5):
        await expiry.sweep(session, now=ends - timedelta(days=days_before))
    assert await _mails(session, brand) == ["asha.example expires in 30 days", "asha.example expires in 7 days", "asha.example expires tomorrow", "asha.example expires today"]
    text = await session.scalar(select(OutboxEmail.text_body).where(OutboxEmail.tenant_id == brand.id, OutboxEmail.subject.endswith("today")))
    assert "company you bought it from" in text and "keeps working at" in text and "http" in text and "Pay" not in text
    assert await session.scalar(select(func.count()).where(TeamNotification.tenant_id == brand.id, TeamNotification.kind == "domain_expiry")) == 1
    assert "domain-expiry" in CLIENT_KINDS


async def test_a_client_who_renewed_is_not_reminded(platform, session, make_merchant, make_brand, registry):
    brand = await _live(session, make_merchant, make_brand, autopaid=False)
    await _domain(session, brand, "renewed.example")
    ends = registry["renewed.example"] = NOW + timedelta(days=33)
    await expiry.sweep(session, now=NOW)
    registry["renewed.example"] = ends + timedelta(days=365)
    await expiry.sweep(session, now=NOW + timedelta(days=4))  # 29 days left on our record, renewed since
    assert await _mails(session, brand) == []
    asked = registry["asked"]
    await expiry.sweep(session, now=NOW + timedelta(days=5))
    assert registry["asked"] == asked  # not again for a week
    await expiry.sweep(session, now=NOW + timedelta(days=12))
    assert registry["asked"] == asked + 1


async def test_the_team_types_the_date_when_the_registry_cannot_say(platform, session, admin, make_merchant, make_brand, registry, monkeypatch):  # noqa: F811
    brand = await _live(session, make_merchant, make_brand, autopaid=False)
    await _domain(session, brand, "typed.example")
    domain_id = await session.scalar(select(TenantDomain.id).where(TenantDomain.domain == "typed.example"))
    day = (datetime.now(timezone.utc) + timedelta(days=5)).date()
    url = f"{PLATFORM}/domains/{domain_id}/expiry"
    assert (await platform.put(url, json={"expires_on": str(day)}, headers=brand.owner.headers)).status_code == 403
    r = await platform.put(url, json={"expires_on": str(day)}, headers=admin)
    assert r.status_code == 200 and r.json()["data"]["expiry_source"] == "team"
    await expiry.sweep(session)
    assert len(await _mails(session, brand)) == 1  # the failed lookup kept the typed date
    shown = (await platform.get(BILLING, headers=brand.headers)).json()["data"]["domain_notices"]
    assert shown[0]["title"].startswith("typed.example expires in")
    await session.execute(update(TenantDomain).where(TenantDomain.id == domain_id).values(expires_at=datetime.now(timezone.utc) - timedelta(days=2)))
    await session.commit()
    shown = (await platform.get(BILLING, headers=brand.headers)).json()["data"]["domain_notices"]
    assert "expired on" in shown[0]["title"] and "still works at" in shown[0]["text"]
    assert (await platform.get(RESOLVE, headers=at(brand))).status_code == 200  # name.ecommee.online is not affected
    monkeypatch.setattr(get_settings(), "feature_domain_reminders", False)
    assert (await platform.get(BILLING, headers=brand.headers)).json()["data"]["domain_notices"] == []
    assert await expiry.sweep(session) == {"checked": 0, "reminded": 0, "failed": 0}


async def test_the_registry_lookup(monkeypatch):
    asked = []

    async def get(url):
        asked.append(url)
        if url == expiry.IANA:
            return {"services": [[["in"], ["https://rdap.registry.example/"]], [["bad"], ["http://plain.example/"]]]}
        if url.endswith("/domain/asha.co.in"):
            return {"events": [{"eventAction": "registration", "eventDate": "2020-01-01T00:00:00Z"}, {"eventAction": "expiration", "eventDate": "2027-01-05T10:00:00Z"}]}
        return None

    monkeypatch.setattr(expiry, "_get", get)
    monkeypatch.setattr(expiry, "_servers", (0.0, {}))
    assert await expiry.look_up("shop.asha.co.in") == datetime(2027, 1, 5, 10, tzinfo=timezone.utc)
    assert asked[1:] == ["https://rdap.registry.example/domain/shop.asha.co.in", "https://rdap.registry.example/domain/asha.co.in"]
    assert await expiry.look_up("nothing.co.in") is None and not asked[-1].endswith("/co.in")
    assert await expiry.look_up("x.bad") is None and await expiry.look_up("x.unknown") is None


# -------------------------------------------------------- extras in client links


async def test_a_link_with_an_extra(platform, session, admin, razorpay):  # noqa: F811
    options = (await platform.get(f"{ADMIN}/options", headers=admin)).json()["data"]
    assert {e["key"] for e in options["extras"]["BASIC"]} == {"customer_accounts", "staff_login", "gst_invoices"} and options["extra_price"] == {"monthly": 24900, "yearly": 249900}
    await _create(platform, admin, expect=400, extras={"product_feed": 1})
    await _create(platform, admin, expect=400, extras={"customer_accounts": 1, "staff_login": 1})
    link = await _filled(platform, admin, extras={"customer_accounts": 1}, own_domain=True)
    assert (link["quote"]["total"], link["quote"]["then"]) == (119900 + 24900 + 49900, 69900 + 24900)
    await _post(platform, "save", link, expect=422, extras={})  # chosen with the team, not in the browser
    await _paid(platform, razorpay, link)
    tenant = await _store(session)
    tenant_id = tenant.id
    row = await session.scalar(select(StoreAddon).where(StoreAddon.tenant_id == tenant_id, StoreAddon.key == "customer_accounts"))
    assert (row.quantity, row.paid_until) == (1, None)
    assert (await get_entitlements(session, tenant_id)).has(Feature.CUSTOMER_ACCOUNTS)
    from app.subscriptions.payments import start_prepaid_plan

    await start_prepaid_plan(session, tenant_id, datetime.now(timezone.utc))
    await session.commit()
    session.expire_all()
    end = await session.scalar(select(BrandSubscription.current_period_end).where(BrandSubscription.tenant_id == tenant_id))
    assert (await extras.rows(session, tenant_id))["customer_accounts"].paid_until == end  # runs with the first month
    assert (await quote(session, tenant_id, "BASIC", "monthly")).total == 69900 + 24900
