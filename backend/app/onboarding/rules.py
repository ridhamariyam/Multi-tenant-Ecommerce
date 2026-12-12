"""What a sign-up must contain before it can be sent for review.

Answers are one JSON document, one key per wizard step:
  shop: town, instagram
  look: logo_url, color, tagline, about
  catalogue: categories [str], products [{name, price, photo_url, category}]
  delivery: area, charge, days, cod (bool), returns, address, support_whatsapp, razorpay_ready (bool)
"""

from __future__ import annotations

import math
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

MIN_PRODUCTS = 3
PRODUCT_LIMITS = {"BASIC": 5, "PRO": 15}  # what the one-time setup covers
PLANS = tuple(PRODUCT_LIMITS)


def product_limit(plan_code: str | None) -> int:
    return PRODUCT_LIMITS.get(plan_code or "BASIC", PRODUCT_LIMITS["BASIC"])


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _number(value: Any) -> bool:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(number) and number >= 0


def missing(answers: dict, plan_code: str | None) -> list[str]:
    """Plain messages, each naming the step to fix. Empty when the application is complete."""
    look = answers.get("look") or {}
    catalogue = answers.get("catalogue") or {}
    delivery = answers.get("delivery") or {}
    products = catalogue.get("products") or []
    out: list[str] = []
    if not _text(look.get("logo_url")):
        out.append("Look: add your logo")
    if not _text(look.get("about")):
        out.append("Look: tell shoppers about your shop")
    if not [c for c in catalogue.get("categories") or [] if _text(c)]:
        out.append("Products: add the categories you sell")
    if len(products) < MIN_PRODUCTS:
        out.append(f"Products: add at least {MIN_PRODUCTS} products")
    limit = product_limit(plan_code)
    if len(products) > limit:
        name = "Pro" if plan_code == "PRO" else "Basic"
        out.append(f"Products: {name} includes up to {limit} products")
    if any(not (_text(p.get("photo_url")) and _text(p.get("name")) and _number(p.get("price")) and float(p["price"]) > 0) for p in products):
        out.append("Products: add a photo, name and price for every product")
    if not _number(delivery.get("charge")):
        out.append("Delivery & payments: enter your delivery charge")
    if not _text(delivery.get("days")):
        out.append("Delivery & payments: enter your usual delivery time")
    if not isinstance(delivery.get("cod"), bool):
        out.append("Delivery & payments: choose whether you take cash on delivery")
    if not _text(delivery.get("returns")):
        out.append("Delivery & payments: choose your returns policy")
    if not _text(delivery.get("address")):
        out.append("Delivery & payments: enter your shop address")
    if plan_code not in PLANS:
        out.append("Plan & pay: choose Basic or Pro")
    return out


async def under_review(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    """The brand signed up on ecommee.online and is not live yet."""
    from app.onboarding.models import LIVE, StoreApplication

    status = await session.scalar(select(StoreApplication.status).where(StoreApplication.tenant_id == tenant_id))
    return status is not None and status != LIVE


async def paid(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    """Whether the brand has paid for its plan (a payment recorded, or an active Razorpay subscription)."""
    from sqlalchemy import func

    from app.subscriptions.constants import SubscriptionStatus
    from app.subscriptions.models import BrandSubscription, PlanPayment

    if await session.scalar(select(func.count()).select_from(PlanPayment).where(PlanPayment.tenant_id == tenant_id)):
        return True
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id))
    return bool(sub and sub.billing_provider == "razorpay" and sub.status == SubscriptionStatus.ACTIVE.value)


async def established(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    """A brand already trading (store open, or orders taken) did not come through sign-up and must not start one."""
    from sqlalchemy import func

    from app.orders.models import Order
    from app.stores.models import Store

    if await session.scalar(select(Store.id).where(Store.tenant_id == tenant_id, Store.published.is_(True))):
        return True
    return bool(await session.scalar(select(func.count()).select_from(Order).where(Order.tenant_id == tenant_id)))
