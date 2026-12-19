"""A Classic store's own design: draft in the console, shoppers see it only once published."""

from __future__ import annotations

from tests.brands.test_storefront_resolve import _publish, at

DESIGN = "/api/v1/brand/design"
STOREFRONT = "/api/v1/storefront/design"


def content(title: str = "Launches", href: str = "/products?sort=newest") -> dict:
    return {
        "name": "Camaleon",
        "header": {"region": "IN", "searchPlaceholder": "Search", "promo": [{"text": "Free delivery", "link": "/products"}]},
        "home": [
            {"kind": "products", "title": title, "products": [], "fromStore": 16, "link": href},
            {"kind": "image_banner", "picture": {"src": "https://cdn.example.com/a.jpg", "mobile": None, "alt": "Banner"}, "href": None, "hidden": True},
        ],
    }


async def _shopper_sees(platform, brand, **headers):
    return await platform.get(STOREFRONT, headers=at(f"{brand.subdomain}.localhost", **headers))


async def test_a_draft_is_hidden_from_shoppers_until_published(platform, brand_a):
    await _publish(platform, brand_a)
    assert (await _shopper_sees(platform, brand_a)).json()["data"] is None  # no design yet: the code template

    saved = await platform.put(f"{DESIGN}/draft", json={"content": content("New this week")}, headers=brand_a.headers)
    assert saved.status_code == 200, saved.text
    assert (await _shopper_sees(platform, brand_a)).json()["data"] is None  # still the template

    published = await platform.post(f"{DESIGN}/publish", headers=brand_a.headers)
    assert published.status_code == 200, published.text
    live = (await _shopper_sees(platform, brand_a)).json()["data"]
    assert live["home"][0]["title"] == "New this week" and live["home"][1]["hidden"] is True
    state = (await platform.get(DESIGN, headers=brand_a.headers)).json()["data"]
    assert state["draft"] is None and state["published_at"] is not None


async def test_the_preview_link_shows_the_draft_only_for_its_own_store(platform, brand_a, brand_b):
    await _publish(platform, brand_a)
    await _publish(platform, brand_b)
    await platform.put(f"{DESIGN}/draft", json={"content": content("Draft title")}, headers=brand_a.headers)
    token = (await platform.post(f"{DESIGN}/preview", headers=brand_a.headers)).json()["data"]["token"]

    draft = (await _shopper_sees(platform, brand_a, **{"X-Design-Preview": token})).json()["data"]
    assert draft["home"][0]["title"] == "Draft title"
    other = await _shopper_sees(platform, brand_b, **{"X-Design-Preview": token})
    assert other.status_code == 401  # brand A's link never opens brand B's draft
    forged = await _shopper_sees(platform, brand_a, **{"X-Design-Preview": "not-a-token"})
    assert forged.status_code == 401


async def test_unsafe_links_and_pictures_are_refused(platform, brand_a):
    for bad in ("javascript:alert(1)", "//evil.example.com", "http://plain.example.com", "data:text/html,hi"):
        response = await platform.put(f"{DESIGN}/draft", json={"content": content(href=bad)}, headers=brand_a.headers)
        assert response.status_code == 400, bad
    for good in ("/collections/shirts", "https://wa.me/919446113511", "mailto:shop@example.com", "tel:+919446113511", ""):
        response = await platform.put(f"{DESIGN}/draft", json={"content": content(href=good)}, headers=brand_a.headers)
        assert response.status_code == 200, (good, response.text)


async def test_a_design_needs_a_header_and_home(platform, brand_a):
    response = await platform.put(f"{DESIGN}/draft", json={"content": {"home": "nope"}}, headers=brand_a.headers)
    assert response.status_code == 400


async def test_discard_and_reset(platform, brand_a):
    await _publish(platform, brand_a)
    await platform.put(f"{DESIGN}/draft", json={"content": content("One")}, headers=brand_a.headers)
    await platform.post(f"{DESIGN}/publish", headers=brand_a.headers)
    await platform.put(f"{DESIGN}/draft", json={"content": content("Two")}, headers=brand_a.headers)

    discarded = (await platform.delete(f"{DESIGN}/draft", headers=brand_a.headers)).json()["data"]
    assert discarded["draft"] is None and discarded["published"]["home"][0]["title"] == "One"
    assert (await platform.post(f"{DESIGN}/publish", headers=brand_a.headers)).status_code == 400  # nothing to publish

    await platform.delete(DESIGN, headers=brand_a.headers)
    assert (await _shopper_sees(platform, brand_a)).json()["data"] is None  # back to the code template


async def test_a_brand_only_ever_sees_its_own_design(platform, brand_a, brand_b):
    await platform.put(f"{DESIGN}/draft", json={"content": content("A only")}, headers=brand_a.headers)

    theirs = (await platform.get(DESIGN, headers=brand_b.headers)).json()["data"]
    assert theirs["draft"] is None and theirs["published"] is None


async def test_only_a_signed_in_store_manager_can_edit(platform, make_merchant, brand_a, session):
    await _publish(platform, brand_a)
    staff = await make_merchant("viewer@design.example.com")
    response = await platform.put(f"{DESIGN}/draft", json={"content": content()}, headers=at(f"{brand_a.subdomain}.localhost"))
    assert response.status_code == 401  # no session
    response = await platform.put(f"{DESIGN}/draft", json={"content": content()}, headers=staff.headers)
    assert response.status_code in (401, 403, 404)  # a platform session is not a brand token: refused


async def test_store_colours_are_checked_as_colours(platform, brand_a):
    design = {**content(), "skin": {"primary": "#5F259F", "hover": "#4B1B80", "card": "#fff"}}
    assert (await platform.put(f"{DESIGN}/draft", json={"content": design}, headers=brand_a.headers)).status_code == 200
    for bad in ("red;background:url(https://x)", "javascript:x", "#12345"):
        design = {**content(), "skin": {"hover": bad}}
        assert (await platform.put(f"{DESIGN}/draft", json={"content": design}, headers=brand_a.headers)).status_code == 400, bad
