"""Phase 2, steps 1 to 3: the price list, creating a client, and the private link."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, update

from app.client_links.models import ClientLink
from app.core.config import get_settings
from app.lifecycle.models import Salesperson, StoreSetup, TeamNotification
from app.partners.models import CommissionContract, CustomerAttribution, LedgerEntry
from app.subscriptions.payments import record_payment
from tests.brands.test_partners import _h, _partner, _rules

ADMIN = "/api/v1/platform/admin/client-links"
PARTNER = "/api/v1/partner/client-links"
SALES = "/api/v1/sales/client-links"
PUBLIC = "/api/v1/client-links"
CLIENT = {"client_name": "Asha", "shop_name": "Asha Silks", "whatsapp": "98470 12345", "plan_code": "BASIC"}


@pytest.fixture
async def admin(make_merchant):
    return (await make_merchant("boss@ecommee.example", platform_admin=True)).headers


async def _create(platform, headers, base=ADMIN, expect=201, **extra):
    r = await platform.post(base, json={**CLIENT, **extra}, headers=headers)
    assert r.status_code == expect, r.text
    return r.json().get("data") or r.json()


def _token(link) -> str:
    return link["url"].rsplit("/", 1)[1]


async def _expire(session, link_id):
    await session.execute(update(ClientLink).where(ClientLink.id == link_id).values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
    await session.commit()


# ------------------------------------------------------------ price list


async def test_levels_and_prices(platform, admin):
    rows = {r["key"]: r["amount"] for r in (await platform.get(f"{ADMIN}/prices", headers=admin)).json()["data"]}
    custom = {key: rows.pop(key) for key in list(rows) if key.startswith("custom:")}
    assert len(custom) == 15 and custom["custom:small_build"] == 399900 and custom["custom:large_software_yearly"] == 2199900
    assert rows == {"level:classic": 50000, "level:premium": 70000, "level:pro": 100000, "domain:BASIC": 49900, "domain:PRO": 0,
                    "extra:monthly": 24900, "extra:yearly": 249900, "whatsapp:offer": 120, "whatsapp:order": 20}
    levels = (await platform.get(f"{ADMIN}/options", headers=admin)).json()["data"]["levels"]
    assert [(x["name"], x["amount"]) for x in levels] == [("Default", 0), ("Classic", 50000), ("Premium", 70000), ("Pro template", 100000)]
    r = await platform.put(f"{ADMIN}/prices/level:premium", json={"amount": 80000}, headers=admin)
    assert r.json()["data"]["amount"] == 80000
    levels = (await platform.get(f"{ADMIN}/options", headers=admin)).json()["data"]["levels"]
    assert levels[2]["amount"] == 80000
    for wrong in ("level:default", "level:pulse", "nope"):  # Default is always free; a template has no price of its own
        assert (await platform.put(f"{ADMIN}/prices/{wrong}", json={"amount": 1}, headers=admin)).status_code == 404
    await _create(platform, admin, level="pulse", expect=400)


async def test_options_say_what_each_plan_includes(platform, admin, monkeypatch):
    async def options():
        return (await platform.get(f"{ADMIN}/options", headers=admin)).json()["data"]

    data = await options()
    basic, pro, custom = (data["included"][plan] for plan in ("BASIC", "PRO", "CUSTOM"))
    assert "Your own domain" in pro and "Your own domain" not in basic
    assert basic[0] != pro[0] and "products" in basic[0] and "products" in pro[0]  # each plan's own limits
    assert custom and not set(custom) & set(pro)
    view = (await platform.post(f"{PUBLIC}/open", json={"token": _token(await _create(platform, admin, plan_code="PRO"))})).json()["data"]
    assert view["included"] == pro  # the client reads the same list
    assert [(x["name"], x["starts_from"], x["build"], x["plan_monthly"]) for x in data["custom_sizes"]] == [
        ("Small", False, 399900, 29900), ("Medium", False, 999900, 59900), ("Large", True, 2499900, 99900)]  # fmt: skip
    monkeypatch.setattr(get_settings(), "feature_custom_prices", False)
    assert (await options())["custom_sizes"] == []


@pytest.mark.parametrize(
    "choice, total, then",
    [
        ({"plan_code": "BASIC"}, 119900, 69900),
        ({"plan_code": "PRO"}, 199900, 149900),
        ({"plan_code": "BASIC", "billing_period": "yearly"}, 819900, 769900),
        ({"plan_code": "BASIC", "level": "classic", "own_domain": True}, 219800, 69900),
        ({"plan_code": "PRO", "level": "pro"}, 299900, 149900),
        ({"plan_code": "PRO", "own_domain": True}, 199900, 149900),
    ],
)
async def test_totals(platform, admin, choice, total, then):
    q = (await platform.post(f"{ADMIN}/quote", json=choice, headers=admin)).json()["data"]
    assert (q["total"], q["then"]) == (total, then)
    assert sum(line["amount"] for line in q["lines"]) + q["tax"] == total


async def test_nobody_can_send_a_price(platform, admin):
    for extra in ({"total": 1}, {"amount": 1}, {"price": 1}):
        await _create(platform, admin, expect=422, **extra)


# --------------------------------------------------------- the link itself


async def test_create_open_and_statuses(platform, session, admin):
    link = await _create(platform, admin)
    assert (link["status"], link["state"], link["whatsapp"], link["commission"]) == ("not_sent", "active", "919847012345", None)
    assert link["whatsapp_url"].startswith("https://wa.me/919847012345?text=Hi%20Asha")
    assert _token(link) in link["whatsapp_url"]
    row = await session.scalar(select(ClientLink))
    assert _token(link) not in row.token_hash + row.token_encrypted
    days = datetime.fromisoformat(link["expires_at"]) - datetime.now(timezone.utc)
    assert timedelta(days=6, hours=23) < days <= timedelta(days=7)
    assert (await platform.post(f"{ADMIN}/{link['id']}/sent", headers=admin)).json()["data"]["status"] == "sent"
    view = (await platform.post(f"{PUBLIC}/open", json={"token": _token(link)})).json()["data"]
    assert (view["state"], view["shop_name"], view["quote"]["total"]) == ("active", "Asha Silks", 119900)
    assert (await platform.get(ADMIN, headers=admin)).json()["data"][0]["status"] == "opened"


async def test_a_guessed_link_says_nothing(platform, admin):
    await _create(platform, admin)
    r = await platform.post(f"{PUBLIC}/open", json={"token": "x" * 43})
    assert r.status_code == 404 and "Asha" not in r.text


async def test_expired_link_ask_and_renew(platform, session, admin):
    link = await _create(platform, admin)
    token = {"token": _token(link)}
    assert (await platform.post(f"{PUBLIC}/ask-new", json=token)).status_code == 409  # it still works
    await _expire(session, link["id"])
    view = (await platform.post(f"{PUBLIC}/open", json=token)).json()["data"]
    assert (view["state"], view["asked"], view["quote"], view["client_name"]) == ("expired", False, None, None)
    for _ in range(2):  # asking twice makes one inbox item
        assert (await platform.post(f"{PUBLIC}/ask-new", json=token)).json()["data"]["asked"] is True
    assert await session.scalar(select(func.count()).where(TeamNotification.kind == "client_link")) == 1
    row = (await platform.get(ADMIN, headers=admin)).json()["data"][0]
    assert row["renewal_asked_at"] and row["whatsapp_url"] is None
    renewed = (await platform.post(f"{ADMIN}/{link['id']}/renew", headers=admin)).json()["data"]
    assert (renewed["state"], renewed["renewal_asked_at"], renewed["url"]) == ("active", None, link["url"])
    assert (await platform.post(f"{PUBLIC}/open", json=token)).json()["data"]["state"] == "active"


async def test_cancelled_and_paid_links(platform, session, admin):
    link = await _create(platform, admin)
    assert (await platform.post(f"{ADMIN}/{link['id']}/cancel", headers=admin)).json()["data"]["state"] == "cancelled"
    assert (await platform.post(f"{PUBLIC}/open", json={"token": _token(link)})).json()["data"]["quote"] is None
    await session.execute(update(ClientLink).values(paid_at=func.now(), cancelled_at=None))
    await session.commit()
    for action in ("renew", "cancel"):
        assert (await platform.post(f"{ADMIN}/{link['id']}/{action}", headers=admin)).status_code == 409


async def test_a_price_change_reaches_an_unpaid_link(platform, admin):
    link = await _create(platform, admin, level="classic")
    r = await platform.put(f"{ADMIN}/prices/level:classic", json={"amount": 75000}, headers=admin)
    assert r.status_code == 200
    view = (await platform.post(f"{PUBLIC}/open", json={"token": _token(link)})).json()["data"]
    assert view["quote"]["total"] == 119900 + 75000


@pytest.mark.parametrize("number", ["1234567890", "+1 415 555 0100", "98470123456789"])
async def test_bad_numbers(platform, admin, number):
    await _create(platform, admin, expect=400, whatsapp=number)


# ------------------------------------------------------------- duplicates


async def test_duplicate_phone_or_email_warns_first(platform, session, admin, make_merchant, make_brand):
    owner = await make_merchant("asha@shops.example")
    owner.account.phone = "+91 98470-12345"
    await session.commit()
    await make_brand(owner, "Old Asha Store")
    r = await _create(platform, admin, expect=409)
    assert "Old Asha Store" in r["message"] and "phone number" in r["message"]
    r = await _create(platform, admin, expect=409, whatsapp="9847099999", email="ASHA@shops.example")
    assert "email already has a store" in r["message"]
    await _create(platform, admin, confirm_duplicate=True)
    r = await _create(platform, admin, expect=409, whatsapp="9847012345")
    assert "working link" in r["message"]


async def test_a_partner_is_not_told_whose_store_it_is(platform, session, make_merchant, make_brand):
    owner = await make_merchant("asha@shops.example")
    owner.account.phone = "9847012345"
    await make_brand(owner, "Old Asha Store")
    partner = await _partner(session, "Archa")
    partner.can_create_links = True
    await session.commit()
    r = await _create(platform, _h(partner), base=PARTNER, expect=409)
    assert "already has a store" in r["message"] and "Old Asha Store" not in str(r)


# --------------------------------------------- partners and salespeople


async def test_partner_needs_the_switch_and_sees_only_their_own(platform, session, admin):
    archa, other = await _partner(session, "Archa"), await _partner(session, "Other")
    await _create(platform, _h(archa), base=PARTNER, expect=403)
    assert (await platform.get("/api/v1/partner/me", headers=_h(archa))).json()["data"]["can_create_links"] is False
    for person in (archa, other):
        r = await platform.put(f"{ADMIN}/people/partner/{person.id}", json={"can_create_links": True}, headers=admin)
        assert r.json()["data"]["can_create_links"] is True
    mine = await _create(platform, _h(archa), base=PARTNER, found_by="me")
    assert (mine["found_by"], mine["found_by_name"], mine["commission"]) == ("partner", "Archa", "Commission to be decided")
    await _create(platform, _h(archa), base=PARTNER, expect=422, amount=1)
    assert (await platform.get(PARTNER, headers=_h(other))).json()["data"] == []
    assert (await platform.post(f"{PARTNER}/{mine['id']}/cancel", headers=_h(other))).status_code == 404
    assert len((await platform.get(ADMIN, headers=admin)).json()["data"]) == 1
    await platform.put(f"{ADMIN}/people/partner/{archa.id}", json={"can_create_links": False}, headers=admin)
    assert (await platform.get(PARTNER, headers=_h(archa))).status_code == 403


async def test_salesperson_can_be_switched_on_too(platform, session, admin, make_merchant):
    account = await make_merchant("archa@sales.example")
    person = Salesperson(name="Archa", email="archa@sales.example", account_id=account.account.id)
    session.add(person)
    await session.commit()
    await _create(platform, account.headers, base=SALES, expect=403)
    await platform.put(f"{ADMIN}/people/salesperson/{person.id}", json={"can_create_links": True}, headers=admin)
    link = await _create(platform, account.headers, base=SALES)
    assert (link["found_by"], link["found_by_name"], link["commission"]) == ("salesperson", "Archa", "Commission to be decided")
    me = (await platform.get("/api/v1/sales/me", headers=account.headers)).json()["data"]
    assert me["can_create_links"] is True


async def test_only_super_admin_reaches_the_admin_routes(platform, session, make_merchant):
    owner = (await make_merchant("owner@shops.example")).headers
    partner = await _partner(session, "Archa")
    for headers in (owner, _h(partner), {}):
        for path in ("", "/prices", "/people", "/options"):
            assert (await platform.get(f"{ADMIN}{path}", headers=headers)).status_code in (401, 403)


async def test_super_admin_chooses_who_found_the_client(platform, session, admin):
    partner = await _partner(session, "Archa")
    link = await _create(platform, admin, found_by="partner", person_id=str(partner.id))
    assert link["found_by_name"] == "Archa"
    await _create(platform, admin, expect=400, found_by="partner", whatsapp="9847000001")
    pending = await _partner(session, "Waiting", active=False)
    await _create(platform, admin, expect=400, found_by="partner", person_id=str(pending.id), whatsapp="9847000001")


# --------------------------------------------------- one finder, no money


async def test_never_both_a_partner_and_a_salesperson(platform, session, admin, make_merchant, make_brand):
    partner = await _partner(session, "Archa")
    person = Salesperson(name="Sam")
    session.add(person)
    await session.commit()
    one = await make_brand(await make_merchant("one@shops.example"), "Shop One")
    two = await make_brand(await make_merchant("two@shops.example"), "Shop Two")
    sales = f"/api/v1/platform/admin/salespeople/{person.id}/clients"
    give = {"code": partner.referral_code, "reason": "brought by them"}
    attributions = "/api/v1/platform/partners/attributions"
    assert (await platform.post(attributions, json={"tenant_id": str(one.id), **give}, headers=admin)).status_code == 201
    assert (await platform.post(sales, json={"tenant_id": str(one.id)}, headers=admin)).status_code == 409
    r = await platform.put(f"/api/v1/platform/admin/clients/{one.id}/setup", json={"salesperson_id": str(person.id)}, headers=admin)
    assert r.status_code == 409
    assert (await platform.post(sales, json={"tenant_id": str(two.id)}, headers=admin)).status_code == 200
    assert (await platform.post(attributions, json={"tenant_id": str(two.id), **give}, headers=admin)).status_code == 409


@pytest.mark.parametrize("held", [True, False])
async def test_commission_on_hold_earns_nothing(platform, session, admin, make_merchant, make_brand, held):
    from app.lifecycle.service import commission_report, get_setup

    await _rules(session)
    partner, person = await _partner(session, "Archa"), Salesperson(name="Sam")
    session.add(person)
    await session.flush()
    by_partner = await make_brand(await make_merchant("one@shops.example"), "Shop One", plan="BASIC")
    by_sales = await make_brand(await make_merchant("two@shops.example"), "Shop Two", plan="BASIC")
    session.add(CustomerAttribution(tenant_id=by_partner.id, partner_id=partner.id, code_used=partner.referral_code))
    (await get_setup(session, by_sales.id)).salesperson_id = person.id
    await get_setup(session, by_partner.id)
    await session.flush()
    await session.execute(update(StoreSetup).values(commission_on_hold=held))
    now = datetime.now(timezone.utc)
    for brand in (by_partner, by_sales):
        await record_payment(session, brand.id, plan_code="BASIC", billing_period="monthly", amount=69900, reference=f"ref-{brand.id}", provider="razorpay", paid_at=now)
    await session.commit()
    earned = 0 if held else 1
    assert await session.scalar(select(func.count()).select_from(LedgerEntry)) == earned
    assert await session.scalar(select(func.count()).select_from(CommissionContract)) == earned
    from app.lifecycle.service import IST

    assert len(await commission_report(session, f"{now.astimezone(IST):%Y-%m}")) == earned
    # The partner stays on record either way.
    assert await session.scalar(select(CustomerAttribution.partner_id)) == partner.id


async def test_switched_off_by_default(platform, admin, monkeypatch):
    from app.core.config import Settings

    assert Settings.model_fields["feature_client_links"].default is False
    monkeypatch.setattr(get_settings(), "feature_client_links", False)
    assert (await platform.get(ADMIN, headers=admin)).status_code == 403
    assert (await platform.post(f"{PUBLIC}/open", json={"token": "x" * 43})).status_code == 403


async def test_the_website_shows_only_what_is_on_sale(platform, admin, monkeypatch):
    offers = (await platform.get("/api/v1/plans/offers")).json()["data"]
    assert [(c["name"], c["build"], c["plan_monthly"], c["plan_yearly"], c["software_monthly"], c["software_yearly"], c["starts_from"]) for c in offers["custom"]] == [
        ("Small", 399900, 29900, 329900, 59900, 659900, False),
        ("Medium", 999900, 59900, 659900, 99900, 1099900, False),
        ("Large", 2499900, 99900, 1099900, 199900, 2199900, True),
    ]
    assert [(a["key"], a.get("once"), a.get("monthly"), a.get("yearly")) for a in offers["addons"]] == [
        ("classic", 50000, None, None), ("premium", 70000, None, None), ("pro", 100000, None, None), ("domain", 49900, None, None), ("extra", None, 24900, 249900)]
    await platform.put(f"{ADMIN}/prices/custom:small_build", json={"amount": 450000}, headers=admin)  # the team's price, not one fixed in the code
    assert (await platform.get("/api/v1/plans/offers")).json()["data"]["custom"][0]["build"] == 450000
    monkeypatch.setattr(get_settings(), "feature_custom_prices", False)
    monkeypatch.setattr(get_settings(), "feature_paid_extras", False)
    assert (await platform.get("/api/v1/plans/offers")).json()["data"] == {"custom": [], "addons": [], "soon": []}
