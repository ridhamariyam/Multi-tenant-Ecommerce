"""GET /reviews/highlights: the home page's testimonials, from the store's own reviews."""

from __future__ import annotations

from app.ratings.models import Review
from tests.ratings.conftest import REVIEWS


def _review(tenant, product_id, rating, comment, *, approved=True, verified=False) -> Review:
    return Review(
        tenant_id=tenant.id, product_id=product_id, rating=rating, title=None, comment=comment,
        is_verified_purchase=verified, is_approved=approved,
    )


async def test_highlights_are_approved_good_reviews_with_words_and_no_personal_details(
    client, session, tenant, reviewable_product, other_tenant_review
):
    product_id = reviewable_product["product"]["id"]
    session.add_all([
        _review(tenant, product_id, 5, "Beautiful fabric, the colour is exactly as shown.", verified=True),
        _review(tenant, product_id, 4, "Fits well and arrived quickly in Kochi."),
        _review(tenant, product_id, 3, "It was fine, nothing special about this one."),
        _review(tenant, product_id, 5, "Lovely!"),  # too short to quote
        _review(tenant, product_id, 5, "Hidden by the store until they approve it.", approved=False),
    ])
    await session.commit()

    response = await client.get(f"{REVIEWS}/highlights", params={"limit": 6})

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert [h["comment"] for h in data] == [
        "Beautiful fabric, the colour is exactly as shown.",  # verified first
        "Fits well and arrived quickly in Kochi.",
    ]
    assert data[0]["product_name"] == reviewable_product["product"]["name"]
    # Acme's review never shows on Zeen; no names, accounts or orders are exposed.
    assert set(data[0]) == {"id", "rating", "title", "comment", "is_verified_purchase", "product_name", "product_slug"}


async def test_highlights_limit_is_bounded(client, tenant):
    assert (await client.get(f"{REVIEWS}/highlights", params={"limit": 50})).status_code == 422
