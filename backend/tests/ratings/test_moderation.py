from __future__ import annotations

from tests.ratings.conftest import ADMIN_REVIEWS, REVIEWS


async def test_the_store_cannot_hide_a_review(client, admin_headers, reviewable_product, review):
    for approved in (False, True):
        response = await client.patch(
            f"{ADMIN_REVIEWS}/{review['id']}",
            json={"is_approved": approved},
            headers=admin_headers,
        )
        assert response.status_code == 403, response.text

    product_id = reviewable_product["product"]["id"]
    listed = await client.get(f"{REVIEWS}/product/{product_id}")
    assert [item["id"] for item in listed.json()["data"]] == [review["id"]]


async def test_the_store_has_no_way_to_delete_a_review(client, admin_headers, review):
    response = await client.delete(f"{ADMIN_REVIEWS}/{review['id']}", headers=admin_headers)

    assert response.status_code in (404, 405)


async def test_moderation_list_carries_page_meta(client, admin_headers, review):
    response = await client.get(ADMIN_REVIEWS, headers=admin_headers)

    assert response.status_code == 200, response.text
    assert response.json()["meta"]["total_items"] == 1


async def test_moderation_list_is_scoped_to_the_tenant(
    other_client, other_admin_headers, review
):
    response = await other_client.get(ADMIN_REVIEWS, headers=other_admin_headers)

    assert response.status_code == 200, response.text
    assert response.json()["data"] == []


async def test_the_store_sees_every_review_on_the_product(
    client, admin_headers, reviewable_product, review
):
    product_id = reviewable_product["product"]["id"]
    moderation = await client.get(f"{ADMIN_REVIEWS}/product/{product_id}", headers=admin_headers)
    assert moderation.status_code == 200, moderation.text
    assert [item["id"] for item in moderation.json()["data"]] == [review["id"]]

    summary = await client.get(f"{ADMIN_REVIEWS}/product/{product_id}/summary", headers=admin_headers)
    assert summary.json()["data"]["total_reviews"] == 1
    assert summary.json()["data"]["average_rating"] == 4.0


async def test_per_product_moderation_views_need_staff(
    client, customer_headers, reviewable_product, review
):
    product_id = reviewable_product["product"]["id"]

    listed = await client.get(
        f"{ADMIN_REVIEWS}/product/{product_id}", headers=customer_headers
    )
    assert listed.status_code == 403

    summary = await client.get(
        f"{ADMIN_REVIEWS}/product/{product_id}/summary", headers=customer_headers
    )
    assert summary.status_code == 403


async def test_per_product_moderation_is_scoped_to_the_tenant(
    other_client, other_admin_headers, reviewable_product, review
):
    product_id = reviewable_product["product"]["id"]

    response = await other_client.get(
        f"{ADMIN_REVIEWS}/product/{product_id}", headers=other_admin_headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["data"] == []
