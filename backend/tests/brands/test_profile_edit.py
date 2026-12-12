from __future__ import annotations

ME = "/api/v1/platform/auth/me"
USER_ME = "/api/v1/auth/me"


async def test_an_owner_edits_their_name_and_phone(platform, make_merchant, make_brand):
    owner = await make_merchant("profile@brands.example.com")
    brand = await make_brand(owner, "Profile Brand")

    response = await platform.patch(ME, json={"name": "  Alzam Ibrahim ", "phone": " +91 90000 11111 "}, headers=owner.headers)
    assert response.status_code == 200, response.text
    assert response.json()["data"]["name"] == "Alzam Ibrahim"
    assert response.json()["data"]["phone"] == "+91 90000 11111"

    me = await platform.get(ME, headers=owner.headers)
    assert me.json()["data"]["phone"] == "+91 90000 11111"
    # The owner's staff row in the brand shows the new name.
    staff = await platform.get(USER_ME, headers=brand.headers)
    assert staff.json()["data"]["name"] == "Alzam Ibrahim"


async def test_a_blank_phone_clears_it_and_a_blank_name_is_refused(platform, make_merchant):
    owner = await make_merchant("profile-clear@brands.example.com")
    await platform.patch(ME, json={"name": "Owner", "phone": "9000011111"}, headers=owner.headers)
    cleared = await platform.patch(ME, json={"name": "Owner", "phone": "  "}, headers=owner.headers)
    assert cleared.status_code == 200
    assert cleared.json()["data"]["phone"] is None

    refused = await platform.patch(ME, json={"name": "   ", "phone": None}, headers=owner.headers)
    assert refused.status_code == 422


async def test_editing_needs_a_signed_in_account(platform):
    response = await platform.patch(ME, json={"name": "Nobody"})
    assert response.status_code == 401
