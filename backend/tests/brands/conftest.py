"""Two brands, A and B, created through the real registration API.

Accounts are created directly (the sign-up endpoint is covered on its own in
test_platform_auth.py) so the suites do not spend the per-IP sign-up limit.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from uuid import UUID

import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import hash_password
from app.merchants.models import MerchantAccount
from app.merchants.security import create_merchant_token
from tests.conftest import _client_for

PASSWORD = "brand-test-password"
# A host no brand owns: platform and brand-token requests must not need one.
PLATFORM_HOST = "platform.test"


@dataclass
class Merchant:
    account: MerchantAccount

    @property
    def headers(self) -> dict[str, str]:
        token = create_merchant_token(self.account.id, "merchant_access")
        return {"Authorization": f"Bearer {token}"}


@dataclass
class Brand:
    id: UUID
    owner: Merchant
    subdomain: str
    token: str

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


@pytest_asyncio.fixture(loop_scope="session")
async def platform(session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async for c in _client_for(session, PLATFORM_HOST):
        yield c


@pytest_asyncio.fixture(loop_scope="session")
async def make_merchant(session: AsyncSession):
    async def _make(email: str, *, platform_admin: bool = False) -> Merchant:
        account = MerchantAccount(
            email=email,
            name=email.split("@")[0].title(),
            password_hash=await hash_password(PASSWORD),
            is_platform_admin=platform_admin,
        )
        session.add(account)
        await session.commit()
        return Merchant(account)

    return _make


async def open_store(session: AsyncSession, brand: Brand) -> None:
    """Mark the store published in the database: one already open to shoppers (e.g. from before 22 Dec 2026)."""
    from sqlalchemy import func, update

    from app.stores.models import Store

    await session.execute(update(Store).where(Store.tenant_id == brand.id).values(published=True, published_at=func.now()))
    await session.commit()


@pytest_asyncio.fixture(loop_scope="session")
async def make_brand(platform: AsyncClient, session: AsyncSession):
    async def _make(owner: Merchant, name: str, *, plan: str = "PRO", features: tuple[str, ...] = (), **extra) -> Brand:
        """A new brand. Most tests are not about plans, so it gets Pro (active) unless asked.

        plan="TRIAL" keeps what registration gives: Basic, nothing paid yet (there is no free trial).
        features: extra features switched on for this store only (feature_overrides),
        e.g. the extras and the parked "not included" features their own tests need.
        """
        from app.subscriptions.constants import SubscriptionStatus
        from app.subscriptions.service import SubscriptionService

        response = await platform.post(
            "/api/v1/brands/register", json={"name": name, **extra}, headers=owner.headers
        )
        assert response.status_code == 201, response.text
        data = response.json()["data"]
        if plan != "TRIAL":
            await SubscriptionService(session, UUID(data["brand"]["id"])).change_plan(plan, SubscriptionStatus.ACTIVE)
        if features:
            from sqlalchemy import select

            from app.subscriptions.models import BrandSubscription

            sub = await session.scalar(
                select(BrandSubscription).where(BrandSubscription.tenant_id == UUID(data["brand"]["id"]))
            )
            sub.feature_overrides = {**(sub.feature_overrides or {}), **{str(f): True for f in features}}
            await session.commit()
        return Brand(
            id=UUID(data["brand"]["id"]),
            owner=owner,
            subdomain=data["store"]["subdomain"],
            token=data["token"]["access_token"],
        )

    return _make


@pytest_asyncio.fixture(loop_scope="session")
async def put_on_sale(session: AsyncSession):
    """Put a hidden plan back on sale for one test (only Basic is on sale since 2026-12-12).

    For tests of buying, switching and renewing a plan other than Basic, so that
    code stays covered for when Pro is sold again.
    """
    from sqlalchemy import update

    from app.subscriptions.models import SubscriptionPlan
    from app.subscriptions.service import ensure_default_plans

    async def _put(code: str) -> None:
        await ensure_default_plans(session)
        await session.execute(update(SubscriptionPlan).where(SubscriptionPlan.code == code).values(is_public=True, is_active=True))
        await session.commit()

    return _put


@pytest_asyncio.fixture(loop_scope="session")
async def brand_a(make_merchant, make_brand) -> Brand:
    return await make_brand(await make_merchant("owner-a@brands.example.com"), "Brand Alpha")


@pytest_asyncio.fixture(loop_scope="session")
async def brand_b(make_merchant, make_brand) -> Brand:
    return await make_brand(await make_merchant("owner-b@brands.example.com"), "Brand Beta")


async def create_product(client: AsyncClient, brand: Brand, name: str, *, active: bool = True) -> dict:
    category = await client.post(
        "/api/v1/catalogue/categories", json={"name": f"{name} category"}, headers=brand.headers
    )
    assert category.status_code == 201, category.text
    product = await client.post(
        "/api/v1/catalogue/products",
        json={
            "category_id": category.json()["data"]["id"],
            "name": name,
            "status": "ACTIVE" if active else "DRAFT",
            "images": [{"url": "https://cdn.example.com/product.jpg", "is_primary": True}],
        },
        headers=brand.headers,
    )
    assert product.status_code == 201, product.text
    return product.json()["data"]


async def create_sellable_product(client: AsyncClient, brand: Brand, name: str, *, stock: int = 5, price: str = "999.00") -> dict:
    """An ACTIVE product with one ACTIVE variant holding `stock` units. Returns the product (with "variant_id")."""
    product = await create_product(client, brand, name)
    sku = "".join(ch for ch in name.upper() if ch.isalnum())[:20] + f"-{abs(hash(name)) % 10000}"
    variant = await client.post(
        f"/api/v1/catalogue/products/{product['id']}/variants",
        json={"sku": sku, "name": "Free size", "price": price, "status": "ACTIVE", "initial_quantity": stock},
        headers=brand.headers,
    )
    assert variant.status_code == 201, variant.text
    return {**product, "variant_id": variant.json()["data"]["id"]}


def _png() -> bytes:
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (60, 90), (200, 180, 160)).save(buffer, format="PNG")
    return buffer.getvalue()


async def upload_cover(client: AsyncClient, brand: Brand) -> str:
    response = await client.post(
        "/api/v1/catalogue/images/upload", files={"file": ("cover.png", _png(), "image/png")}, headers=brand.headers
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["url"]


async def create_look(client: AsyncClient, brand: Brand, title: str, product_ids: list[str], *, publish: bool = True):
    """A look with a cover and one pin per product. Returns the publish response when publishing."""
    pins = [{"product_id": pid, "x": 0.5, "y": round(0.1 + 0.1 * i, 2)} for i, pid in enumerate(product_ids)]
    created = await client.post(
        "/api/v1/admin/looks",
        json={"title": title, "cover_url": await upload_cover(client, brand), "pins": pins},
        headers=brand.headers,
    )
    assert created.status_code == 201, created.text
    if not publish:
        return created
    return await client.post(
        f"/api/v1/admin/looks/{created.json()['data']['id']}/publish", json={"published": True}, headers=brand.headers
    )
