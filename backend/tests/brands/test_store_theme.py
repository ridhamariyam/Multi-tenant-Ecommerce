"""Store themes as data: presets, draft, publish, discard, versions, restore, plans, isolation."""

from __future__ import annotations

import copy

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.audit.models import AuditLog
from app.subscriptions.constants import SubscriptionStatus
from app.subscriptions.service import SubscriptionService
from app.themes.constants import TEMPLATES
from app.themes.presets import PRESETS, preset
from app.themes.schemas import ThemeDocument

THEME = "/api/v1/brand/theme"
STORE = "/api/v1/brand/store"
RESOLVE = "/api/v1/storefront/resolve"


def _code(response) -> str:
    return response.json()["error"]["code"]


def _renamed(document: dict, heading: str) -> dict:
    """The document with its product grid's heading changed (an edit the editor could make)."""
    document = copy.deepcopy(document)
    for section in document["sections"]:
        if section["type"] == "product_grid":
            section["settings"]["heading"] = heading
    return document


async def _published_store(platform, brand) -> dict[str, str]:
    await platform.post(f"{STORE}/publish", json={"published": True}, headers=brand.headers)
    return {"Host": f"{brand.subdomain}.localhost"}


# ---------------------------------------------------------------- the schema and presets


@pytest.mark.parametrize("template", TEMPLATES)
def test_every_preset_is_a_valid_document(template):
    document = ThemeDocument.model_validate(PRESETS[template])
    assert document.template == template
    # A preset round-trips unchanged: what the migration froze is what the schema stores.
    assert document.model_dump(mode="json") == PRESETS[template]


def test_preset_returns_a_copy():
    first = preset("classic")
    first["sections"].clear()
    assert preset("classic")["sections"]


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["sections"].append(copy.deepcopy(d["sections"][0])),  # duplicate id
        lambda d: d["sections"].reverse(),  # runway lookbook not first
        lambda d: d["sections"][1]["settings"].update(colour="red"),  # unknown setting
        lambda d: d["tokens"]["colors"].update(text="navy"),  # not a hex colour
        lambda d: d["tokens"]["fonts"].update(body="Comic Sans MS"),  # font not loaded
        lambda d: d.update(template="neon"),
        lambda d: d["sections"].append({"id": "x", "type": "marquee", "settings": {}}),
        lambda d: d["sections"].append(
            {"id": "bad-link", "type": "text_banner", "settings": {"title": "Hi", "link": "javascript:alert(1)"}}
        ),
        lambda d: d["sections"].append(
            {"id": "other-host", "type": "text_banner", "settings": {"title": "Hi", "link": "//evil.example"}}
        ),
    ],
)
def test_the_schema_refuses_unsafe_or_malformed_documents(change):
    document = preset("luxe")
    change(document)
    with pytest.raises(ValidationError):
        ThemeDocument.model_validate(document)


# ---------------------------------------------------------------- reading and resolve


async def test_a_new_store_gets_classic_as_version_one(platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("new@theme.example.com"), "New Theme", plan="TRIAL")

    data = (await platform.get(THEME, headers=brand.headers)).json()["data"]

    assert data["template"] == "classic" and data["published_version"] == 1
    assert data["published"] == PRESETS["classic"] and data["draft"] is None
    assert data["editable"] is False  # Basic trial: no theme editor
    versions = (await platform.get(f"{THEME}/versions", headers=brand.headers)).json()["data"]
    assert [(v["version"], v["source"], v["current"]) for v in versions] == [(1, "created", True)]


async def test_resolve_serves_the_published_theme_and_stays_uncached_for_previews(platform, brand_a):
    host = {"Host": f"{brand_a.subdomain}.localhost"}
    preview = await platform.get(RESOLVE, headers={**host, **brand_a.headers})
    assert preview.json()["data"]["theme"] == PRESETS["classic"]
    assert preview.headers["cache-control"] == "private, no-store"

    await _published_store(platform, brand_a)
    live = await platform.get(RESOLVE, headers=host)
    assert live.json()["data"]["theme"] == PRESETS["classic"]
    assert live.headers["cache-control"] == "public, max-age=60"


async def test_choosing_a_template_in_store_settings_publishes_its_preset(platform, brand_a):
    host = await _published_store(platform, brand_a)

    assert (await platform.put(STORE, json={"theme": "street"}, headers=brand_a.headers)).status_code == 200

    data = (await platform.get(THEME, headers=brand_a.headers)).json()["data"]
    assert data["template"] == "street" and data["published_version"] == 2
    assert (await platform.get(RESOLVE, headers=host)).json()["data"]["theme"] == PRESETS["street"]
    versions = (await platform.get(f"{THEME}/versions", headers=brand_a.headers)).json()["data"]
    assert [(v["version"], v["template"], v["source"]) for v in versions] == [(2, "street", "template"), (1, "classic", "created")]
    # Choosing the same template again adds nothing.
    await platform.put(STORE, json={"theme": "street", "name": "Same"}, headers=brand_a.headers)
    assert (await platform.get(THEME, headers=brand_a.headers)).json()["data"]["published_version"] == 2


# ---------------------------------------------------------------- the editor flow


async def test_draft_publish_and_restore(platform, session, brand_a):
    host = await _published_store(platform, brand_a)
    original = (await platform.get(THEME, headers=brand_a.headers)).json()["data"]["published"]

    saved = await platform.put(f"{THEME}/draft", json=_renamed(original, "Our edit"), headers=brand_a.headers)
    assert saved.status_code == 200, saved.text
    assert saved.json()["data"]["draft"]["sections"][1]["settings"]["heading"] == "Our edit"
    # Shoppers still see the published theme until it is published.
    assert (await platform.get(RESOLVE, headers=host)).json()["data"]["theme"] == original

    published = await platform.post(f"{THEME}/publish", headers=brand_a.headers)
    assert published.status_code == 200
    data = published.json()["data"]
    assert data["draft"] is None and data["published_version"] == 2
    live = (await platform.get(RESOLVE, headers=host)).json()["data"]["theme"]
    assert live["sections"][1]["settings"]["heading"] == "Our edit"

    # Restore version 1: it comes back as the draft, then goes live on publish.
    restored = await platform.post(f"{THEME}/versions/1/restore", headers=brand_a.headers)
    assert restored.json()["data"]["draft"] == original
    await platform.post(f"{THEME}/publish", headers=brand_a.headers)
    assert (await platform.get(RESOLVE, headers=host)).json()["data"]["theme"] == original
    versions = (await platform.get(f"{THEME}/versions", headers=brand_a.headers)).json()["data"]
    assert [(v["version"], v["current"]) for v in versions] == [(3, True), (2, False), (1, False)]

    # Each change is in the brand's activity log.
    actions = set(await session.scalars(select(AuditLog.action).where(AuditLog.tenant_id == brand_a.id)))
    assert {"save_draft", "publish", "restore_version"} <= actions


async def test_discard_and_errors(platform, brand_a):
    published = (await platform.get(THEME, headers=brand_a.headers)).json()["data"]["published"]
    await platform.put(f"{THEME}/draft", json=_renamed(published, "Scrap"), headers=brand_a.headers)

    discarded = await platform.delete(f"{THEME}/draft", headers=brand_a.headers)
    assert discarded.status_code == 200 and discarded.json()["data"]["draft"] is None

    nothing = await platform.post(f"{THEME}/publish", headers=brand_a.headers)
    assert nothing.status_code == 409 and _code(nothing) == "THEME_NO_DRAFT"
    missing = await platform.post(f"{THEME}/versions/99/restore", headers=brand_a.headers)
    assert missing.status_code == 404 and _code(missing) == "THEME_VERSION_NOT_FOUND"
    bad = await platform.put(f"{THEME}/draft", json={**published, "sections": "nope"}, headers=brand_a.headers)
    assert bad.status_code == 422


async def test_draft_from_template(platform, brand_a):
    started = await platform.post(f"{THEME}/draft/template", json={"template": "ethnic"}, headers=brand_a.headers)
    assert started.status_code == 200
    assert started.json()["data"]["draft"] == PRESETS["ethnic"]
    assert started.json()["data"]["template"] == "classic"  # nothing is live yet


# ---------------------------------------------------------------- plans


@pytest.mark.parametrize("plan", ["TRIAL", "BASIC"])
async def test_basic_cannot_edit_but_can_discard(plan, platform, make_merchant, make_brand):
    brand = await make_brand(await make_merchant(f"{plan.lower()}@theme-plan.example.com"), f"{plan} Theme Plan", plan=plan)
    published = (await platform.get(THEME, headers=brand.headers)).json()["data"]["published"]

    for response in (
        await platform.put(f"{THEME}/draft", json=_renamed(published, "x"), headers=brand.headers),
        await platform.post(f"{THEME}/draft/template", json={"template": "classic"}, headers=brand.headers),
        await platform.post(f"{THEME}/versions/1/restore", headers=brand.headers),
    ):
        assert response.status_code == 403 and _code(response) == "FEATURE_NOT_IN_PLAN"
        assert response.json()["error"]["details"][0]["feature"] == "theme_editor"
    assert (await platform.delete(f"{THEME}/draft", headers=brand.headers)).status_code == 200


async def test_a_draft_cannot_switch_to_a_template_the_plan_lacks(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("drafttpl@theme-plan.example.com"), "Draft Template", plan="GROWTH")
    await platform.post(f"{THEME}/draft/template", json={"template": "luxe"}, headers=brand.headers)

    # Downgraded with a luxe draft pending: the editor and luxe are both gone.
    await SubscriptionService(session, brand.id).change_plan("BASIC", SubscriptionStatus.ACTIVE)
    refused = await platform.post(f"{THEME}/publish", headers=brand.headers)
    assert refused.status_code == 403 and _code(refused) == "FEATURE_NOT_IN_PLAN"
    data = (await platform.get(THEME, headers=brand.headers)).json()["data"]
    assert data["template"] == "classic" and data["editable"] is False


async def test_a_downgrade_keeps_the_published_theme(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("keeps@theme-plan.example.com"), "Keeps Theme", plan="GROWTH")
    host = await _published_store(platform, brand)
    await platform.put(STORE, json={"theme": "street"}, headers=brand.headers)
    edited = preset("street")
    edited["sections"] = [s for s in edited["sections"] if s["type"] != "service_tiles"]
    await platform.put(f"{THEME}/draft", json=edited, headers=brand.headers)
    await platform.post(f"{THEME}/publish", headers=brand.headers)

    await SubscriptionService(session, brand.id).change_plan("BASIC", SubscriptionStatus.ACTIVE)

    live = (await platform.get(RESOLVE, headers=host)).json()["data"]
    assert live["store"]["theme"] == "street" and live["theme"] == edited


# ---------------------------------------------------------------- isolation


async def test_a_brand_never_sees_or_restores_another_brands_theme(platform, brand_a, brand_b):
    await platform.put(STORE, json={"theme": "street"}, headers=brand_b.headers)
    await platform.post(f"{THEME}/draft/template", json={"template": "luxe"}, headers=brand_b.headers)

    a = (await platform.get(THEME, headers=brand_a.headers)).json()["data"]
    assert a["template"] == "classic" and a["draft"] is None
    a_versions = (await platform.get(f"{THEME}/versions", headers=brand_a.headers)).json()["data"]
    assert [v["version"] for v in a_versions] == [1]
    # B has a version 2; A asking for "2" finds none of its own.
    stolen = await platform.post(f"{THEME}/versions/2/restore", headers=brand_a.headers)
    assert stolen.status_code == 404
    # A's discard and publish leave B's draft alone.
    await platform.delete(f"{THEME}/draft", headers=brand_a.headers)
    assert (await platform.get(THEME, headers=brand_b.headers)).json()["data"]["draft"] == PRESETS["luxe"]


async def test_the_theme_needs_a_brand_token(platform, brand_a):
    # Same as the rest of /brand: with no token there is no brand to act for.
    for method, path in (("get", THEME), ("put", f"{THEME}/draft"), ("post", f"{THEME}/publish")):
        response = await getattr(platform, method)(path)
        assert response.status_code == (await getattr(platform, method)(STORE if method != "post" else f"{STORE}/publish")).status_code
        assert response.status_code in (401, 404)
    # Nor does the storefront host lend a shopper the brand's theme API.
    host = await _published_store(platform, brand_a)
    assert (await platform.get(THEME, headers=host)).status_code in (401, 403)
