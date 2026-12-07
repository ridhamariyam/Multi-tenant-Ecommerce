"""Store templates by plan.

Basic (and its trial) uses the fixed Classic template; every other template
needs theme_templates_all (Growth and above). A downgrade never changes a live
store: it keeps the theme it has, but can only stay on it or go to Classic.
"""

from __future__ import annotations

import pytest

from app.subscriptions.constants import SubscriptionStatus
from app.subscriptions.service import SubscriptionService

STORE = "/api/v1/brand/store"
RESOLVE = "/api/v1/storefront/resolve"


def _refused(response) -> None:
    assert response.status_code == 403, response.text
    error = response.json()["error"]
    assert error["code"] == "FEATURE_NOT_IN_PLAN"
    detail = error["details"][0]
    assert detail["feature"] == "theme_templates_all" and detail["upgrade_plan"] == "GROWTH"


@pytest.mark.parametrize("plan", ["TRIAL", "BASIC", "GROWTH", "PRO"])
async def test_a_new_store_starts_on_classic(plan, platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant(f"{plan.lower()}@themes.example.com"), f"{plan} Themes", plan=plan)

    assert (await platform.get(STORE, headers=brand.headers)).json()["data"]["theme"] == "classic"


@pytest.mark.parametrize("plan", ["TRIAL", "BASIC"])
async def test_basic_keeps_classic_but_can_restyle_it(plan, platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant(f"{plan.lower()}@themes.example.com"), f"{plan} Themes", plan=plan)

    for theme in ("street", "modern", "luxe", "ethnic", "runway", "minimal"):
        _refused(await platform.put(STORE, json={"theme": theme}, headers=brand.headers))

    # Logo and colours are every plan's; so is (re)choosing Classic.
    styled = await platform.put(
        STORE, json={"theme": "classic", "primary_color": "#0a7d5a", "logo_url": "https://cdn.example/logo.png"},
        headers=brand.headers,
    )
    assert styled.status_code == 200, styled.text
    assert styled.json()["data"]["theme"] == "classic" and styled.json()["data"]["primary_color"] == "#0a7d5a"


@pytest.mark.parametrize("plan", ["GROWTH", "PRO"])
async def test_growth_and_above_choose_any_template(plan, platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant(f"{plan.lower()}@themes.example.com"), f"{plan} Themes", plan=plan)

    for theme in ("street", "modern", "luxe", "ethnic", "classic"):
        changed = await platform.put(STORE, json={"theme": theme}, headers=brand.headers)
        assert changed.status_code == 200 and changed.json()["data"]["theme"] == theme


async def test_theme_names_from_before_the_engine_map_to_templates(platform, make_merchant, make_brand):
    """runway and minimal drew the luxe storefront; old clients may still send them."""
    brand = await make_brand(await make_merchant("legacy@themes.example.com"), "Legacy Themes", plan="GROWTH")

    for old, template in (("runway", "luxe"), ("minimal", "modern")):
        changed = await platform.put(STORE, json={"theme": old}, headers=brand.headers)
        assert changed.status_code == 200 and changed.json()["data"]["theme"] == template


async def test_a_downgrade_keeps_the_live_theme_but_locks_switching(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("down@themes.example.com"), "Down Themes", plan="GROWTH")
    await platform.put(STORE, json={"theme": "street"}, headers=brand.headers)
    await platform.post(f"{STORE}/publish", json={"published": True}, headers=brand.headers)

    await SubscriptionService(session, brand.id).change_plan("BASIC", SubscriptionStatus.ACTIVE)

    # The live store is untouched.
    host = {"Host": f"{brand.subdomain}.localhost"}
    assert (await platform.get(RESOLVE, headers=host)).json()["data"]["store"]["theme"] == "street"
    # Saving other settings (with or without the current theme) still works.
    kept = await platform.put(STORE, json={"name": "Renamed", "theme": "street"}, headers=brand.headers)
    assert kept.status_code == 200 and kept.json()["data"]["theme"] == "street"
    # Another template is refused; Classic is allowed, and then there's no way back.
    _refused(await platform.put(STORE, json={"theme": "luxe"}, headers=brand.headers))
    assert (await platform.put(STORE, json={"theme": "classic"}, headers=brand.headers)).status_code == 200
    _refused(await platform.put(STORE, json={"theme": "street"}, headers=brand.headers))

    # Upgrading again unlocks at once.
    await SubscriptionService(session, brand.id).change_plan("GROWTH", SubscriptionStatus.ACTIVE)
    assert (await platform.put(STORE, json={"theme": "street"}, headers=brand.headers)).status_code == 200


async def test_an_unknown_theme_is_a_validation_error(platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("bad@themes.example.com"), "Bad Themes")

    assert (await platform.put(STORE, json={"theme": "neon"}, headers=brand.headers)).status_code == 422
