"""Launch, 23 Dec 2026: "Launching soon" labels, designs per template level, and Basic kept out of Pro."""

from __future__ import annotations

import pytest

from app.charges.models import StoreAddon
from app.client_links.prices import DESIGNS, LEVELS
from app.core.config import Settings, get_settings
from app.themes.constants import TEMPLATES

FLAGS, OFFERS, STORE = "/api/v1/platform/flags", "/api/v1/plans/offers", "/api/v1/brand/store"


async def _labels(platform):
    flags = (await platform.get(FLAGS)).json()["data"]
    soon = (await platform.get(OFFERS)).json()["data"]["soon"]
    assert soon == [k for k in ("whatsapp_api", "assistant") if flags[f"{k}_soon"]]  # the website and the dashboard agree
    return soon


async def test_each_label_has_one_setting_and_goes_when_its_feature_is_on(platform, monkeypatch):
    settings = get_settings()
    assert await _labels(platform) == []  # both features are on in the tests
    monkeypatch.setattr(settings, "feature_whatsapp_api", False)
    monkeypatch.setattr(settings, "feature_assistant", False)
    assert await _labels(platform) == ["whatsapp_api", "assistant"]
    monkeypatch.setattr(settings, "feature_assistant", True)  # one never waits for the other
    assert await _labels(platform) == ["whatsapp_api"]
    monkeypatch.setattr(settings, "launching_soon_whatsapp", False)
    assert await _labels(platform) == []
    assert Settings.model_fields["feature_whatsapp_api"].default is False and Settings.model_fields["feature_assistant"].default is False


async def test_announced_features_stay_shut_and_take_no_money(platform, make_merchant, make_brand, monkeypatch):
    brand = await make_brand(await make_merchant("soon@launch.example.com"), "Soon Pro", plan="PRO")
    monkeypatch.setattr(get_settings(), "feature_whatsapp_api", False)
    monkeypatch.setattr(get_settings(), "feature_assistant", False)
    for method, path, body in (
        ("POST", "/api/v1/brand/whatsapp/top-up", {"amount": 20000}),
        ("POST", "/api/v1/brand/assistant", {"question": "How much did I sell?"}),
        ("GET", "/api/v1/brand/assistant", None),
    ):
        r = await platform.request(method, path, json=body, headers=brand.headers)
        assert r.status_code == 403, (path, r.text)


@pytest.mark.parametrize("path", ["/api/v1/brand/whatsapp/campaigns", "/api/v1/brand/assistant", "/api/v1/admin/abandoned-carts", "/api/v1/brand/product-feed"])
async def test_basic_cannot_open_pro_features_by_direct_link(path, platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("basic@launch.example.com"), "Plain Basic", plan="BASIC")
    r = await platform.get(path, headers=brand.headers)
    assert r.status_code == 403, (path, r.status_code, r.text[:200])


def test_every_design_belongs_to_one_level():
    placed = [d for designs in DESIGNS.values() for d in designs]
    assert sorted(placed) == sorted(TEMPLATES) and list(DESIGNS) == list(LEVELS)
    assert DESIGNS == {"default": ("classic",), "classic": ("pulse", "gallery", "rive"), "premium": ("sol", "loom"), "pro": ("swell",)}


async def test_pro_switches_only_to_designs_it_has_paid_for(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("levels@launch.example.com"), "Levels", plan="PRO")

    async def pick(theme):
        return await platform.put(STORE, json={"theme": theme}, headers=brand.headers)

    async def offered():
        rows = (await platform.get("/api/v1/brand/theme/templates", headers=brand.headers)).json()["data"]
        return {r["key"] for r in rows if r["available"]}

    refused = await pick("pulse")
    assert refused.status_code == 403 and "Classic template" in refused.json()["message"]
    assert await offered() == {"classic"}
    session.add(StoreAddon(tenant_id=brand.id, key="template", detail="premium"))
    await session.commit()
    assert await offered() == {"classic", "pulse", "gallery", "rive", "sol", "loom"}
    assert (await pick("loom")).status_code == 200 and (await pick("pulse")).status_code == 200
    assert (await pick("swell")).status_code == 403


async def test_a_custom_stores_design_is_in_its_quote(platform, session, make_merchant, make_brand):
    from app.charges.purchases import may_use

    brand = await make_brand(await make_merchant("custom@launch.example.com"), "Custom Look", plan="CUSTOM")
    assert await may_use(session, brand.id, "swell")
