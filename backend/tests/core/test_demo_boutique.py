"""The demo boutique reset deletes only the demo brand, and everything in it."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.catalogue.models import Category
from app.commands import boutique_images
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
    session.add(Category(tenant_id=tenant.id, name="Sarees"))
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


def test_dupatta_picture_is_drawn():
    png = boutique_images.garment("dupatta", "#c9707c")
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 5000
