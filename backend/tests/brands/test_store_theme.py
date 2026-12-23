"""Store themes as data: presets, draft, publish, discard, versions, restore, plans, isolation."""

from __future__ import annotations

import copy
from datetime import datetime, timezone

import pytest
import pytest_asyncio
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


@pytest.fixture(autouse=True)
def levels_not_sold(monkeypatch):
    """These check the plan's rule on its own; a design's paid level is checked in test_launch.py."""
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "feature_paid_extras", False)



@pytest_asyncio.fixture(loop_scope="session")
async def editor_a(make_merchant, make_brand):
    """A store with the theme editor (an extra switched on for a Custom client)."""
    return await make_brand(await make_merchant("editor-a@theme.example.com"), "Editor Alpha", features=("theme_editor", "theme_custom_css", "theme_advanced_sections"))


@pytest_asyncio.fixture(loop_scope="session")
async def editor_b(make_merchant, make_brand):
    return await make_brand(await make_merchant("editor-b@theme.example.com"), "Editor Beta", features=("theme_editor", "theme_custom_css", "theme_advanced_sections"))

def _code(response) -> str:
    return response.json()["error"]["code"]


def _renamed(document: dict, heading: str) -> dict:
    """The document with its featured rail retitled (an edit the editor could make)."""
    document = copy.deepcopy(document)
    for section in document["sections"]:
        if section["id"] == "featured":
            section["settings"]["title"] = heading
    return document


def _featured_title(document: dict) -> str:
    return next(s for s in document["sections"] if s["id"] == "featured")["settings"]["title"]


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
        lambda d: d["sections"][1]["settings"].update(limit=99),  # out of range
        lambda d: d["sections"][1]["settings"].update(colour="red"),  # unknown setting
        lambda d: d["tokens"]["colors"].update(text="navy"),  # not a hex colour
        lambda d: d["tokens"]["fonts"].update(body="Comic Sans MS"),  # font not loaded
        lambda d: d.update(template="neon"),
        lambda d: d["sections"].append({"id": "x", "type": "ticker", "settings": {}}),
        lambda d: d["sections"].append(
            {"id": "bad-link", "type": "promo_banner", "settings": {"title": "Hi", "link": "javascript:alert(1)"}}
        ),
        lambda d: d["sections"].append(
            {"id": "other-host", "type": "promo_banner", "settings": {"title": "Hi", "link": "//evil.example"}}
        ),
    ],
)
def test_the_schema_refuses_unsafe_or_malformed_documents(change):
    document = preset("classic")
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
    assert live.headers["cache-control"] == "private, no-store"


async def test_choosing_a_template_in_store_settings_publishes_its_preset(platform, brand_a):
    host = await _published_store(platform, brand_a)

    assert (await platform.put(STORE, json={"theme": "pulse"}, headers=brand_a.headers)).status_code == 200

    data = (await platform.get(THEME, headers=brand_a.headers)).json()["data"]
    assert data["template"] == "pulse" and data["published_version"] == 2
    assert (await platform.get(RESOLVE, headers=host)).json()["data"]["theme"] == PRESETS["pulse"]
    versions = (await platform.get(f"{THEME}/versions", headers=brand_a.headers)).json()["data"]
    assert [(v["version"], v["template"], v["source"]) for v in versions] == [(2, "pulse", "template"), (1, "classic", "created")]
    # Choosing the same template again adds nothing.
    await platform.put(STORE, json={"theme": "pulse", "name": "Same"}, headers=brand_a.headers)
    assert (await platform.get(THEME, headers=brand_a.headers)).json()["data"]["published_version"] == 2


# ---------------------------------------------------------------- the editor flow


async def test_draft_publish_and_restore(platform, session, editor_a):
    brand_a = editor_a
    host = await _published_store(platform, brand_a)
    original = (await platform.get(THEME, headers=brand_a.headers)).json()["data"]["published"]

    saved = await platform.put(f"{THEME}/draft", json=_renamed(original, "Our edit"), headers=brand_a.headers)
    assert saved.status_code == 200, saved.text
    assert _featured_title(saved.json()["data"]["draft"]) == "Our edit"
    # Shoppers still see the published theme until it is published.
    assert (await platform.get(RESOLVE, headers=host)).json()["data"]["theme"] == original

    published = await platform.post(f"{THEME}/publish", headers=brand_a.headers)
    assert published.status_code == 200
    data = published.json()["data"]
    assert data["draft"] is None and data["published_version"] == 2
    live = (await platform.get(RESOLVE, headers=host)).json()["data"]["theme"]
    assert _featured_title(live) == "Our edit"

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


async def test_discard_and_errors(platform, editor_a):
    brand_a = editor_a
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


async def test_a_version_of_a_retired_template_is_kept_but_cannot_be_restored(platform, session, editor_a):
    brand_a = editor_a
    """Versions from before schema 2 (luxe, street...) stay in the history for the record."""
    from app.themes.models import StoreThemeVersion

    await platform.get(THEME, headers=brand_a.headers)  # creates version 1
    session.add(StoreThemeVersion(
        tenant_id=brand_a.id, version=2, template="luxe", source="migration",
        document={"schema_version": 1, "template": "luxe", "tokens": {}, "sections": []},
        created_at=datetime.now(timezone.utc),
    ))
    await session.commit()

    versions = (await platform.get(f"{THEME}/versions", headers=brand_a.headers)).json()["data"]
    assert [(v["version"], v["template"], v["restorable"]) for v in versions] == [(2, "luxe", False), (1, "classic", True)]
    refused = await platform.post(f"{THEME}/versions/2/restore", headers=brand_a.headers)
    assert refused.status_code == 409 and _code(refused) == "THEME_VERSION_RETIRED"


async def test_the_gallery_lists_classic_and_pulse_with_what_the_plan_allows(platform, make_merchant, make_brand):
    basic = await make_brand(await make_merchant("gal-basic@theme.example.com"), "Gallery Basic", plan="BASIC")
    growth = await make_brand(await make_merchant("gal-growth@theme.example.com"), "Gallery Growth", plan="GROWTH")

    def rows(response):
        return [(t["key"], t["current"], t["available"]) for t in response.json()["data"]]

    others = ["pulse", "sol", "loom", "gallery", "rive", "swell"]
    assert rows(await platform.get(f"{THEME}/templates", headers=basic.headers)) == [
        ("classic", True, True), *[(k, False, False) for k in others]
    ]
    assert rows(await platform.get(f"{THEME}/templates", headers=growth.headers)) == [
        ("classic", True, True), *[(k, False, True) for k in others]
    ]


async def test_draft_from_template(platform, editor_a):
    brand_a = editor_a
    started = await platform.post(f"{THEME}/draft/template", json={"template": "pulse"}, headers=brand_a.headers)
    assert started.status_code == 200
    assert started.json()["data"]["draft"] == PRESETS["pulse"]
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
    brand = await make_brand(await make_merchant("drafttpl@theme-plan.example.com"), "Draft Template", plan="PRO", features=("theme_editor", "theme_custom_css", "theme_advanced_sections"))
    await platform.post(f"{THEME}/draft/template", json={"template": "pulse"}, headers=brand.headers)

    # Downgraded to Basic with a Pulse draft pending, and the editor switched off
    # for the store: the editor and Pulse are both gone.
    from sqlalchemy import update

    from app.subscriptions.models import BrandSubscription

    await SubscriptionService(session, brand.id).change_plan("BASIC", SubscriptionStatus.ACTIVE)
    await session.execute(update(BrandSubscription).where(BrandSubscription.tenant_id == brand.id).values(feature_overrides={}))
    await session.commit()
    refused = await platform.post(f"{THEME}/publish", headers=brand.headers)
    assert refused.status_code == 403 and _code(refused) == "FEATURE_NOT_IN_PLAN"
    data = (await platform.get(THEME, headers=brand.headers)).json()["data"]
    assert data["template"] == "classic" and data["editable"] is False


async def test_a_downgrade_keeps_the_published_theme(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("keeps@theme-plan.example.com"), "Keeps Theme", plan="PRO", features=("theme_editor", "theme_custom_css", "theme_advanced_sections"))
    host = await _published_store(platform, brand)
    await platform.put(STORE, json={"theme": "pulse"}, headers=brand.headers)
    edited = preset("pulse")
    edited["sections"] = [s for s in edited["sections"] if s["type"] != "trust_badges"]
    await platform.put(f"{THEME}/draft", json=edited, headers=brand.headers)
    await platform.post(f"{THEME}/publish", headers=brand.headers)

    await SubscriptionService(session, brand.id).change_plan("BASIC", SubscriptionStatus.ACTIVE)

    live = (await platform.get(RESOLVE, headers=host)).json()["data"]
    assert live["store"]["theme"] == "pulse" and live["theme"] == edited


# ---------------------------------------------------------------- isolation


async def test_a_brand_never_sees_or_restores_another_brands_theme(platform, editor_a, editor_b):
    brand_a, brand_b = editor_a, editor_b
    await platform.put(STORE, json={"theme": "pulse"}, headers=brand_b.headers)
    await platform.post(f"{THEME}/draft/template", json={"template": "pulse"}, headers=brand_b.headers)

    a = (await platform.get(THEME, headers=brand_a.headers)).json()["data"]
    assert a["template"] == "classic" and a["draft"] is None
    a_versions = (await platform.get(f"{THEME}/versions", headers=brand_a.headers)).json()["data"]
    assert [v["version"] for v in a_versions] == [1]
    # B has a version 2; A asking for "2" finds none of its own.
    stolen = await platform.post(f"{THEME}/versions/2/restore", headers=brand_a.headers)
    assert stolen.status_code == 404
    # A's discard and publish leave B's draft alone.
    await platform.delete(f"{THEME}/draft", headers=brand_a.headers)
    assert (await platform.get(THEME, headers=brand_b.headers)).json()["data"]["draft"] == PRESETS["pulse"]


async def test_the_theme_needs_a_brand_token(platform, brand_a):
    # Same as the rest of /brand: with no token there is no brand to act for.
    for method, path in (("get", THEME), ("put", f"{THEME}/draft"), ("post", f"{THEME}/publish")):
        response = await getattr(platform, method)(path)
        assert response.status_code == (await getattr(platform, method)(STORE if method != "post" else f"{STORE}/publish")).status_code
        assert response.status_code in (401, 404)
    # Nor does the storefront host lend a shopper the brand's theme API.
    host = await _published_store(platform, brand_a)
    assert (await platform.get(THEME, headers=host)).status_code in (401, 403)


# ---------------------------------------------------------------- operator assignment


async def test_an_operator_can_put_any_template_on_any_plan(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("op-basic@theme.example.com"), "Operator Basic", plan="BASIC")
    host = await _published_store(platform, brand)
    admin = await make_merchant("op-admin@platform.example.com", platform_admin=True)
    url = f"/api/v1/platform/admin/brands/{brand.id}/template"

    # The brand itself can't (Basic), the operator can.
    assert (await platform.put(STORE, json={"theme": "pulse"}, headers=brand.headers)).status_code == 403
    assigned = await platform.post(url, json={"template": "pulse"}, headers=admin.headers)
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["data"]["store"]["theme"] == "pulse"

    live = (await platform.get(RESOLVE, headers=host)).json()["data"]
    assert live["store"]["theme"] == "pulse" and live["theme"] == PRESETS["pulse"]
    versions = (await platform.get(f"{THEME}/versions", headers=brand.headers)).json()["data"]
    assert (versions[0]["template"], versions[0]["source"], versions[0]["created_by_user_id"]) == ("pulse", "operator", None)
    # Recorded in the brand's own activity log, by the operator.
    logged = (await session.scalars(select(AuditLog).where(
        AuditLog.tenant_id == brand.id, AuditLog.action == "store.template_assigned"
    ))).all()
    assert len(logged) == 1

    # A template that doesn't exist (or was retired) is a validation error.
    for name in ("neon", "luxe"):
        assert (await platform.post(url, json={"template": name}, headers=admin.headers)).status_code == 422


async def test_template_assignment_is_operator_only(platform, make_merchant, brand_a, brand_b):
    url = f"/api/v1/platform/admin/brands/{brand_b.id}/template"
    assert (await platform.post(url, json={"template": "pulse"}, headers=brand_a.owner.headers)).status_code == 403
    assert (await platform.post(url, json={"template": "pulse"}, headers=brand_a.headers)).status_code == 401
    admin = await make_merchant("op-list@platform.example.com", platform_admin=True)
    listed = (await platform.get("/api/v1/platform/admin/templates", headers=admin.headers)).json()["data"]
    assert [(t["key"], t["in_gallery"], t["every_plan"]) for t in listed] == [
        ("classic", True, True), *[(k, True, False) for k in ("pulse", "sol", "loom", "gallery", "rive", "swell")]
    ]


@pytest.mark.parametrize("template", ["sol", "loom", "gallery", "rive", "swell"])
async def test_a_pro_brand_can_switch_to_each_new_template(template, platform, make_merchant, make_brand):
    # Requirement 2026-12-12: Pro chooses any template, including the five editorial ones.
    # The draft editor is an extra (Custom); Pro picks a template in store settings.
    pro = await make_brand(await make_merchant(f"new-{template}@theme.example.com"), f"New {template}", plan="PRO", features=("theme_editor", "theme_custom_css", "theme_advanced_sections"))
    basic = await make_brand(await make_merchant(f"new-{template}-basic@theme.example.com"), f"Basic {template}", plan="BASIC")

    drafted = await platform.post(f"{THEME}/draft/template", json={"template": template}, headers=pro.headers)
    refused = await platform.post(f"{THEME}/draft/template", json={"template": template}, headers=basic.headers)

    assert drafted.status_code == 200, drafted.text
    assert drafted.json()["data"]["draft"] == PRESETS[template]
    assert refused.status_code == 403


def test_the_new_section_types_validate_and_refuse_bad_settings():
    document = preset("swell")
    ThemeDocument.model_validate(document)
    document["sections"].append({"id": "too-many", "type": "stats", "settings": {"items": [{"value": "1", "label": "x"}] * 5}})
    with pytest.raises(ValidationError):
        ThemeDocument.model_validate(document)


async def test_a_store_says_whether_the_ecommee_team_manages_its_design(platform, brand_a, session):
    from sqlalchemy import update

    from app.stores.models import Store

    before = (await platform.get(STORE, headers=brand_a.headers)).json()["data"]
    await session.execute(update(Store).where(Store.tenant_id == brand_a.id).values(design_managed=True))
    await session.commit()
    after = (await platform.get(STORE, headers=brand_a.headers)).json()["data"]

    assert before["design_managed"] is False  # every store starts with its own design controls
    assert after["design_managed"] is True
