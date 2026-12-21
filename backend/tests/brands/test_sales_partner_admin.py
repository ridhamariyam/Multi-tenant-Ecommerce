"""Super admin manages salespeople and partners: full details, own commission, clients from the Sales tab, removing, and team-added partners."""

from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

from sqlalchemy import select

from app.lifecycle.models import Salesperson, StoreSetup
from app.notifications.models import OutboxEmail
from app.partners.models import Partner
from tests.brands.test_partners import _customer, _partner

ADMIN = "/api/v1/platform/admin"
PARTNERS = "/api/v1/platform/partners"
FULL = {
    "name": "Archa", "phone": "9846000001", "email": "archa@sales.example.com", "is_active": True, "city": "Kochi",
    "address": "MG Road, Kochi", "upi_id": "archa@okhdfc", "bank_holder_name": "Archa S",
    "bank_account_number": "1234 5678 9012", "bank_ifsc": "hdfc0001234", "notes": "Joined Dec", "commission_amount": 25000,
}  # fmt: skip


async def _ops(make_merchant):
    return await make_merchant("ops@sales-admin.example.com", platform_admin=True)


async def test_a_salesperson_keeps_full_details_with_the_bank_account_encrypted(platform, session, make_merchant):
    admin = await _ops(make_merchant)

    added = await platform.post(f"{ADMIN}/salespeople", json=FULL, headers=admin.headers)
    bad = await platform.post(f"{ADMIN}/salespeople", json={**FULL, "email": None, "bank_ifsc": "HDFC123"}, headers=admin.headers)
    person = added.json()["data"]
    row = await session.get(Salesperson, person["id"])
    edited = await platform.put(f"{ADMIN}/salespeople/{person['id']}", json={**FULL, "upi_id": "", "notes": "  "}, headers=admin.headers)

    assert added.status_code == 201, added.text
    assert bad.status_code == 422
    assert person["bank_account_number"] == "123456789012" and person["bank_ifsc"] == "HDFC0001234"
    assert person["city"] == "Kochi" and person["commission_amount"] == 25000
    assert row.bank_account_encrypted and "123456789012" not in row.bank_account_encrypted
    assert edited.json()["data"]["upi_id"] is None and edited.json()["data"]["notes"] is None
    assert edited.json()["data"]["bank_account_number"] == "123456789012"


async def test_clients_are_assigned_and_removed_from_the_sales_tab_with_the_persons_own_commission(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    a = await make_brand(await make_merchant("sa-a@sales-admin.example.com"), "Shop A", plan="TRIAL")
    b = await make_brand(await make_merchant("sa-b@sales-admin.example.com"), "Shop B", plan="TRIAL")
    archa = (await platform.post(f"{ADMIN}/salespeople", json=FULL, headers=admin.headers)).json()["data"]
    ravi = (await platform.post(f"{ADMIN}/salespeople", json={"name": "Ravi"}, headers=admin.headers)).json()["data"]
    await platform.put(f"{ADMIN}/clients/{b.id}/setup", json={"salesperson_id": ravi["id"], "commission_amount": 10000}, headers=admin.headers)

    first = await platform.post(f"{ADMIN}/salespeople/{archa['id']}/clients", json={"tenant_id": str(a.id)}, headers=admin.headers)
    moved = await platform.post(f"{ADMIN}/salespeople/{archa['id']}/clients", json={"tenant_id": str(b.id)}, headers=admin.headers)
    clients = {c["name"]: c["commission"] for c in moved.json()["data"]["clients"]}
    not_theirs = await platform.delete(f"{ADMIN}/salespeople/{ravi['id']}/clients/{a.id}", headers=admin.headers)
    removed = await platform.delete(f"{ADMIN}/salespeople/{archa['id']}/clients/{a.id}", headers=admin.headers)
    outsider = await make_merchant("nobody@sales-admin.example.com")
    refused = await platform.post(f"{ADMIN}/salespeople/{archa['id']}/clients", json={"tenant_id": str(a.id)}, headers=outsider.headers)

    assert first.status_code == 200, first.text
    # Shop A has no amount of its own: Archa's ₹250. Shop B keeps its own ₹100.
    assert clients == {"Shop A": 25000, "Shop B": 10000}
    assert not_theirs.status_code == 404
    assert [c["name"] for c in removed.json()["data"]["clients"]] == ["Shop B"]
    assert refused.status_code == 403
    setups = {s.tenant_id: s.salesperson_id for s in (await session.scalars(select(StoreSetup))).all()}
    assert setups[a.id] is None and str(setups[b.id]) == archa["id"]


async def test_the_salespersons_own_commission_counts_in_the_monthly_report(platform, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    a = await make_brand(await make_merchant("sr-a@sales-admin.example.com"), "Report A", plan="TRIAL")
    archa = (await platform.post(f"{ADMIN}/salespeople", json=FULL, headers=admin.headers)).json()["data"]
    await platform.post(f"{ADMIN}/salespeople/{archa['id']}/clients", json={"tenant_id": str(a.id)}, headers=admin.headers)
    body = {"amount": 69900, "reference": "R-1", "paid_at": datetime(2027, 3, 10, 6, tzinfo=timezone.utc).isoformat(), "plan_code": "BASIC", "billing_period": "monthly"}
    assert (await platform.post(f"{ADMIN}/brands/{a.id}/payments", json=body, headers=admin.headers)).status_code == 201

    report = (await platform.get(f"{ADMIN}/commissions?month=2027-03", headers=admin.headers)).json()["data"]

    assert [(line["client"], line["commission"]) for line in report["lines"]] == [("Report A", 25000)]


async def test_removing_a_salesperson_keeps_their_clients_without_one(platform, session, make_merchant, make_brand):
    admin = await _ops(make_merchant)
    a = await make_brand(await make_merchant("del-a@sales-admin.example.com"), "Kept Shop", plan="TRIAL")
    person = (await platform.post(f"{ADMIN}/salespeople", json={"name": "Gone"}, headers=admin.headers)).json()["data"]
    await platform.post(f"{ADMIN}/salespeople/{person['id']}/clients", json={"tenant_id": str(a.id)}, headers=admin.headers)

    removed = await platform.delete(f"{ADMIN}/salespeople/{person['id']}", headers=admin.headers)
    listed = (await platform.get(f"{ADMIN}/salespeople", headers=admin.headers)).json()["data"]
    client = (await platform.get(f"{ADMIN}/clients/{a.id}", headers=admin.headers)).json()["data"]

    assert removed.status_code == 200, removed.text
    assert listed == []
    assert client["salesperson_id"] is None and client["name"] == "Kept Shop"


async def test_the_team_adds_a_partner_who_sets_a_password_and_accepts_the_terms_once(platform, session, make_merchant):
    admin = await _ops(make_merchant)
    body = {"name": "Neha Partner", "email": " Neha@Partners.example.com ", "phone": "9846000002", "city": "Thrissur"}

    added = await platform.post(PARTNERS, json=body, headers=admin.headers)
    clash = await platform.post(PARTNERS, json=body, headers=admin.headers)
    link = added.json()["data"]["setup_link"]
    token = parse_qs(urlparse(link).query)["token"][0]
    partner = await session.scalar(select(Partner).where(Partner.email == "neha@partners.example.com"))
    status, terms_before = partner.status, partner.terms_accepted_at
    mail = await session.scalar(select(OutboxEmail).where(OutboxEmail.kind == "partner-invite"))
    before = await platform.post("/api/v1/partner/auth/login", json={"email": "neha@partners.example.com", "password": "whatever-123"})
    no_terms = await platform.post("/api/v1/partner/auth/setup", json={"token": token, "password": "neha-password-1"})
    done = await platform.post("/api/v1/partner/auth/setup", json={"token": token, "password": "neha-password-1", "accept_terms": True})
    again = await platform.post("/api/v1/partner/auth/setup", json={"token": token, "password": "other-password-1", "accept_terms": True})
    login = await platform.post("/api/v1/partner/auth/login", json={"email": "neha@partners.example.com", "password": "neha-password-1"})

    assert added.status_code == 201, added.text
    assert clash.status_code == 409
    assert "/partner/setup?token=" in link
    assert status == "active" and terms_before is None
    assert mail is not None and mail.to_address == "neha@partners.example.com"
    assert before.status_code == 401
    assert no_terms.status_code == 400
    assert done.status_code == 200, done.text
    assert again.status_code == 401
    assert login.status_code == 200, login.text
    await session.refresh(partner)
    assert partner.terms_accepted_at is not None


async def test_a_new_setup_link_replaces_the_old_one(platform, session, make_merchant):
    admin = await _ops(make_merchant)
    added = (await platform.post(PARTNERS, json={"name": "Two Links", "email": "two@partners.example.com"}, headers=admin.headers)).json()["data"]
    old = parse_qs(urlparse(added["setup_link"]).query)["token"][0]

    fresh = await platform.post(f"{PARTNERS}/{added['id']}/setup-link", headers=admin.headers)
    new = parse_qs(urlparse(fresh.json()["data"]["setup_link"]).query)["token"][0]
    stale = await platform.post("/api/v1/partner/auth/setup", json={"token": old, "password": "two-password-1", "accept_terms": True})
    works = await platform.post("/api/v1/partner/auth/setup", json={"token": new, "password": "two-password-1", "accept_terms": True})

    assert fresh.status_code == 200, fresh.text
    assert stale.status_code == 401
    assert works.status_code == 200, works.text


async def test_only_a_partner_with_no_history_can_be_removed(platform, session, make_merchant, make_brand):
    from app.core import flags  # noqa: F401  (FEATURE_PARTNERS is forced on in tests)

    admin = await _ops(make_merchant)
    empty = await _partner(session, "Empty Partner")
    busy = await _partner(session, "Busy Partner")
    await _partner(session, "Invited Partner", invite=busy)
    await _customer(session, make_merchant, make_brand, "Partner Customer", busy.referral_code)

    removed = await platform.delete(f"{PARTNERS}/{empty.id}", headers=admin.headers)
    kept = await platform.delete(f"{PARTNERS}/{busy.id}", headers=admin.headers)

    assert removed.status_code == 200, removed.text
    assert kept.status_code == 409
    names = {p["name"] for p in (await platform.get(PARTNERS, headers=admin.headers)).json()["data"]}
    assert "Empty Partner" not in names and "Busy Partner" in names
