"""Shoppers reviewing a product without an account: name, stars, words and up to 3 photos."""

from __future__ import annotations

import io
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image

from app.core.config import get_settings
from tests.ratings.conftest import REVIEWS

GUEST = f"{REVIEWS}/guest"


def _png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 40), (90, 30, 200)).save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def _clean_uploads():
    yield
    root = Path(get_settings().storage_local_path)
    for path in root.rglob("*"):
        if path.is_file():
            path.unlink()


def _form(product_id, **overrides) -> dict:
    return {"product_id": str(product_id), "rating": "5", "name": "Anu K", "comment": "Lovely shirt.", **overrides}


async def test_a_guest_review_with_photos_shows_straight_away(client, reviewable_product):
    product_id = reviewable_product["product"]["id"]
    response = await client.post(
        GUEST,
        data=_form(product_id, name="  Anu   K "),
        files=[("photos", ("a.png", _png(), "image/png")), ("photos", ("b.png", _png(), "image/png"))],
    )

    assert response.status_code == 201, response.text
    review = response.json()["data"]
    assert review["author_name"] == "Anu K"
    assert review["user_id"] is None
    assert review["is_verified_purchase"] is False
    assert review["is_approved"] is True
    assert len(review["images"]) == 2

    listed = await client.get(f"{REVIEWS}/product/{product_id}")
    assert any(r["id"] == review["id"] and r["author_name"] == "Anu K" for r in listed.json()["data"])


async def test_a_guest_review_needs_only_name_and_stars(client, reviewable_product):
    response = await client.post(GUEST, data={"product_id": reviewable_product["product"]["id"], "rating": "4", "name": "Ravi"})

    assert response.status_code == 201, response.text
    assert response.json()["data"]["images"] == []


async def test_a_blank_name_is_refused(client, reviewable_product):
    response = await client.post(GUEST, data=_form(reviewable_product["product"]["id"], name="   "))

    assert response.status_code == 400


async def test_more_than_three_photos_are_refused(client, reviewable_product):
    files = [("photos", (f"{i}.png", _png(), "image/png")) for i in range(4)]
    response = await client.post(GUEST, data=_form(reviewable_product["product"]["id"]), files=files)

    assert response.status_code == 400


async def test_a_file_that_is_not_an_image_is_refused(client, reviewable_product):
    response = await client.post(
        GUEST,
        data=_form(reviewable_product["product"]["id"]),
        files=[("photos", ("x.png", b"not an image", "image/png"))],
    )

    assert response.status_code in (400, 415, 422)


async def test_an_unknown_product_is_refused(client):
    response = await client.post(GUEST, data=_form(uuid4()))

    assert response.status_code == 404


async def test_another_stores_product_cannot_be_reviewed(client, other_tenant_listing):
    response = await client.post(GUEST, data=_form(other_tenant_listing["product"]["id"]))

    assert response.status_code == 404
