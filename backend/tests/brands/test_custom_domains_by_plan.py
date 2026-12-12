"""Growth and above can bring their own domain; it serves only once verified.

Basic (and the Basic trial) is subdomain-only: adding a domain is refused. A
brand that already has a domain when it moves to Basic keeps it: it still
verifies and serves, and can be removed, but no new one can be added.
"""

from __future__ import annotations

import pytest

from app.core.config import get_settings
from app.stores import dns_check
from app.subscriptions.constants import ALL_FEATURES, SubscriptionStatus
from app.subscriptions.models import CustomPlanTerms
from app.subscriptions.service import SubscriptionService

DOMAINS = "/api/v1/brand/domains"
RESOLVE = "/api/v1/storefront/resolve"


@pytest.fixture
def dns(monkeypatch):
    """name -> {type -> values}; plus whether HTTPS works per domain."""
    records: dict[str, dict[str, list[str]]] = {}
    https: dict[str, bool] = {}

    async def fake_txt(name):
        return list(records.get(name, {}).get("TXT", []))

    async def fake_lookup(name, rdtype):
        return list(records.get(name, {}).get(rdtype, []))

    async def fake_certificate(domain):
        return https.get(domain, False)

    monkeypatch.setattr(dns_check, "lookup_txt", fake_txt)
    monkeypatch.setattr(dns_check, "lookup", fake_lookup)
    monkeypatch.setattr(dns_check, "certificate_ready", fake_certificate)
    return records, https


async def _brand(plan, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant(f"{plan.lower()}@domains.example.com"), f"{plan} Domains", plan=plan)
    if plan == "CUSTOM":
        session.add(CustomPlanTerms(
            tenant_id=brand.id, monthly_price=1, yearly_price=1, setup_fee=0, product_limit=None, staff_limit=None,
            published_look_limit=None, monthly_message_quota=0, monthly_ai_images=0, features=ALL_FEATURES,
        ))  # fmt: skip
        await session.commit()
    return brand


@pytest.mark.parametrize("plan", ["GROWTH", "PRO", "CUSTOM"])
async def test_growth_and_above_can_add_verify_and_serve_their_own_domain(plan, platform, session, make_merchant, make_brand, dns):
    records, https = dns
    brand = await _brand(plan, session, make_merchant, make_brand)
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
    host = {"Host": "shop.mybrand.example"}

    added = await platform.post(DOMAINS, json={"domain": "shop.mybrand.example"}, headers=brand.headers)
    assert added.status_code == 201, added.text
    domain = added.json()["data"]
    txt = next(r for r in domain["records"] if r["type"] == "TXT")
    cname = next(r for r in domain["records"] if r["type"] == "CNAME")
    assert txt["name"] == "_ecomme-verify.shop.mybrand.example" and txt["value"] == domain["verification_record"]
    assert cname["name"] == "shop.mybrand.example" and cname["value"] == f"{brand.subdomain}.{get_settings().platform_root_domain}"

    # Unverified: never served.
    assert (await platform.get(RESOLVE, headers=host)).status_code == 404

    records["_ecomme-verify.shop.mybrand.example"] = {"TXT": [domain["verification_record"]]}
    checked = (await platform.post(f"{DOMAINS}/{domain['id']}/check", headers=brand.headers)).json()["data"]
    assert checked["verified"] is True
    assert checked["routing_ok"] is False and "does not point anywhere" in checked["routing_problem"]
    assert checked["live_url"] is None and checked["store_url"].startswith(f"http")  # still on the subdomain
    assert (await platform.get(RESOLVE, headers=host)).json()["data"]["brand"]["name"] == f"{plan} Domains"

    records["shop.mybrand.example"] = {"CNAME": [cname["value"]]}
    https["shop.mybrand.example"] = True
    checked = (await platform.post(f"{DOMAINS}/{domain['id']}/check", headers=brand.headers)).json()["data"]
    assert checked["routing_ok"] is True and checked["certificate_ready"] is True
    assert checked["live_url"] == "https://shop.mybrand.example"


@pytest.mark.parametrize("plan", ["TRIAL", "BASIC"])
async def test_basic_cannot_add_a_domain(plan, platform, session, make_merchant, make_brand):
    brand = await _brand(plan, session, make_merchant, make_brand)

    added = await platform.post(DOMAINS, json={"domain": "shop.basic.example"}, headers=brand.headers)

    assert added.status_code == 403, added.text
    error = added.json()["error"]
    assert error["code"] == "FEATURE_NOT_IN_PLAN"
    assert error["details"][0]["feature"] == "custom_domains" and error["details"][0]["upgrade_plan"] is None  # only Basic is on sale
    assert (await platform.get(DOMAINS, headers=brand.headers)).json()["data"] == []


async def test_a_domain_added_before_a_downgrade_to_basic_keeps_working(platform, session, make_merchant, make_brand, dns):
    records, _ = dns
    brand = await _brand("GROWTH", session, make_merchant, make_brand)
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
    domain = (await platform.post(DOMAINS, json={"domain": "shop.kept.example"}, headers=brand.headers)).json()["data"]

    await SubscriptionService(session, brand.id).change_plan("BASIC", SubscriptionStatus.ACTIVE)

    # Still listed, still verifies, still served.
    assert [d["domain"] for d in (await platform.get(DOMAINS, headers=brand.headers)).json()["data"]] == ["shop.kept.example"]
    records["_ecomme-verify.shop.kept.example"] = {"TXT": [domain["verification_record"]]}
    checked = await platform.post(f"{DOMAINS}/{domain['id']}/check", headers=brand.headers)
    assert checked.status_code == 200 and checked.json()["data"]["verified"] is True
    resolved = await platform.get(RESOLVE, headers={"Host": "shop.kept.example"})
    assert resolved.json()["data"]["brand"]["name"] == "GROWTH Domains"
    # No new one.
    more = await platform.post(DOMAINS, json={"domain": "shop.another.example"}, headers=brand.headers)
    assert more.status_code == 403 and more.json()["error"]["code"] == "FEATURE_NOT_IN_PLAN"
    # Removing is always allowed, and then it is gone for good on Basic.
    assert (await platform.delete(f"{DOMAINS}/{domain['id']}", headers=brand.headers)).status_code == 200
    again = await platform.post(DOMAINS, json={"domain": "shop.kept.example"}, headers=brand.headers)
    assert again.status_code == 403


async def test_routing_is_reported_but_https_waits_for_the_certificate(platform, session, make_merchant, make_brand, dns):
    records, _ = dns
    brand = await _brand("GROWTH", session, make_merchant, make_brand)
    domain = (await platform.post(DOMAINS, json={"domain": "www.slow.example"}, headers=brand.headers)).json()["data"]
    records["_ecomme-verify.www.slow.example"] = {"TXT": [domain["verification_record"]]}
    records["www.slow.example"] = {"CNAME": [f"{brand.subdomain}.{get_settings().platform_root_domain}"]}

    checked = (await platform.post(f"{DOMAINS}/{domain['id']}/check", headers=brand.headers)).json()["data"]

    assert checked["routing_ok"] is True and checked["certificate_ready"] is False and checked["live_url"] is None


async def test_a_domain_pointing_elsewhere_says_so(platform, session, make_merchant, make_brand, dns):
    records, _ = dns
    brand = await _brand("GROWTH", session, make_merchant, make_brand)
    domain = (await platform.post(DOMAINS, json={"domain": "shop.elsewhere.example"}, headers=brand.headers)).json()["data"]
    records["_ecomme-verify.shop.elsewhere.example"] = {"TXT": [domain["verification_record"]]}
    records["shop.elsewhere.example"] = {"CNAME": ["parked.registrar.example"], "A": ["203.0.113.50"]}

    checked = (await platform.post(f"{DOMAINS}/{domain['id']}/check", headers=brand.headers)).json()["data"]

    assert checked["routing_ok"] is False and "points somewhere else" in checked["routing_problem"]


async def test_a_bare_domain_gets_a_records_for_the_platform_ips(platform, session, make_merchant, make_brand, dns, monkeypatch):
    monkeypatch.setattr(get_settings(), "platform_ingress_ips", "198.51.100.7, 198.51.100.8")
    brand = await _brand("GROWTH", session, make_merchant, make_brand)

    domain = (await platform.post(DOMAINS, json={"domain": "mybrand.co.in"}, headers=brand.headers)).json()["data"]

    routing = [r for r in domain["records"] if r["type"] != "TXT"]
    assert [(r["type"], r["name"], r["value"]) for r in routing] == [
        ("A", "mybrand.co.in", "198.51.100.7"), ("A", "mybrand.co.in", "198.51.100.8"),
    ]


async def test_one_domain_cannot_be_claimed_by_two_brands(platform, session, make_merchant, make_brand, dns):
    first = await _brand("GROWTH", session, make_merchant, make_brand)
    second = await _brand("PRO", session, make_merchant, make_brand)

    mine = await platform.post(DOMAINS, json={"domain": "shop.contested.example"}, headers=first.headers)
    theirs = await platform.post(DOMAINS, json={"domain": "shop.contested.example"}, headers=second.headers)

    assert mine.status_code == 201
    assert theirs.status_code == 409 and theirs.json()["error"]["code"] == "STORE_DOMAIN_TAKEN"


def test_bare_domains_and_subdomains_are_told_apart():
    assert dns_check.is_apex("mybrand.com") and dns_check.is_apex("mybrand.co.in")
    assert not dns_check.is_apex("shop.mybrand.com") and not dns_check.is_apex("www.mybrand.co.in")
