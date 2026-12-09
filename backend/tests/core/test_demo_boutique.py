"""The demo boutique reset deletes only the demo brand, and everything in it."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.catalogue.models import Category
from app.commands import demo_photos
from app.commands.demo_boutique import OWNER_EMAIL, SLUG, NotTheDemoBrand, reset
from app.merchants.models import MerchantAccount
from app.tenants.models import Tenant


async def _brand(session, *, owner_email: str) -> Tenant:
    owner = MerchantAccount(email=owner_email, name="Owner", password_hash="x")
    session.add(owner)
    await session.flush()
    tenant = Tenant(name="Nila Boutique", slug=SLUG, is_active=True, owner_account_id=owner.id)
    session.add(tenant)
    await session.flush()
    session.add(Category(tenant_id=tenant.id, name="Shirts"))
    await session.commit()
    return tenant


async def test_reset_deletes_the_demo_brand_and_its_rows(session, tenant):
    demo = await _brand(session, owner_email=OWNER_EMAIL)
    session.add(Category(tenant_id=tenant.id, name="Kept"))
    await session.commit()

    assert await reset(session) is True

    assert await session.scalar(select(Tenant).where(Tenant.id == demo.id)) is None
    assert await session.scalar(select(func.count()).select_from(Category).where(Category.tenant_id == demo.id)) == 0
    # Other brands are untouched.
    assert await session.scalar(select(func.count()).select_from(Category).where(Category.tenant_id == tenant.id)) == 1


async def test_reset_refuses_a_real_brand_on_the_demo_address(session):
    real = await _brand(session, owner_email="someone@shop.test")

    with pytest.raises(NotTheDemoBrand):
        await reset(session)

    assert await session.scalar(select(Tenant.id).where(Tenant.id == real.id)) == real.id


async def test_reset_with_no_demo_brand_does_nothing(session):
    assert await reset(session) is False


def test_every_photo_the_demo_names_is_shipped():
    from app.commands.demo_boutique import BANNERS, LOOK_PHOTOS, PRODUCTS, VIDEO, VIDEO_POSTER

    named = {name for p in PRODUCTS for name in p.photos} | set(LOOK_PHOTOS) | {VIDEO, VIDEO_POSTER}
    for desktop, phone, *_ in BANNERS:
        named |= set(desktop or []) | ({phone} if phone else set())
    assert all((demo_photos.MEDIA / name).is_file() for name in named)
    assert all(p.photos for p in PRODUCTS)


def test_banner_panels_are_jpegs_of_the_asked_size():
    import io

    from PIL import Image

    data = demo_photos.panels(["shirt-2-a.jpg", "top-1-a.jpg", "shirt-2-c.jpg"], width=900, height=300)
    image = Image.open(io.BytesIO(data))
    assert image.format == "JPEG" and image.size == (900, 300)


async def test_store_rules_turn_cod_on_and_match_the_free_delivery_banner(session):
    from decimal import Decimal

    from app.cod.models import CodSettings
    from app.commands.demo_boutique import FREE_DELIVERY_FROM, store_rules
    from app.pricing.models import ShippingSettings

    demo = await _brand(session, owner_email=OWNER_EMAIL)
    session.add(CodSettings(tenant_id=demo.id, is_enabled=False))
    await session.commit()

    await store_rules(session, demo.id)

    cod = await session.scalar(select(CodSettings).where(CodSettings.tenant_id == demo.id))
    shipping = await session.scalar(select(ShippingSettings).where(ShippingSettings.tenant_id == demo.id))
    assert cod.is_enabled is True
    assert shipping.free_shipping_minimum == FREE_DELIVERY_FROM == Decimal("1499.00")
    assert shipping.is_active is True


async def test_policy_pages_are_published_once_and_say_no_14_days(session, tenant):
    from app.cms.models import ContentPage
    from app.commands.demo_boutique import policy_pages

    demo = await _brand(session, owner_email=OWNER_EMAIL)

    assert sorted(await policy_pages(session, demo.id)) == ["privacy", "shipping-returns", "terms"]
    assert await policy_pages(session, demo.id) == []  # a second run adds nothing

    pages = (await session.scalars(select(ContentPage).where(ContentPage.tenant_id == demo.id))).all()
    assert len(pages) == 3
    assert all(p.status == "PUBLISHED" and p.published_at is not None for p in pages)
    assert not any("14 day" in p.body or "14-day" in p.body for p in pages)
    # Nothing is written to another brand.
    assert await session.scalar(select(func.count()).select_from(ContentPage).where(ContentPage.tenant_id == tenant.id)) == 0
