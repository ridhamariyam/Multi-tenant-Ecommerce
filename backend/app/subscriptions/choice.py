"""The plan a client chose at sign-up, until it is paid for.

Kept on their sign-up record (store_applications), so the sign-up form and
Plan & billing always show the same choice. Nothing else changes until they pay:
the payment itself puts the store on the plan it paid for.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ValidationError
from app.subscriptions.models import BrandSubscription, SubscriptionPlan
from app.subscriptions.service import never_paid

PLANS = ("BASIC", "PRO")
PERIODS = ("monthly", "yearly")


@dataclass
class Choice:
    plan_code: str
    billing_period: str


async def _on_sale(session: AsyncSession) -> list[str]:
    from app.subscriptions.entitlements import public_plans

    codes = {p.code for p in await public_plans(session)}
    return [code for code in PLANS if code in codes]


async def current(session: AsyncSession, sub: BrandSubscription | None, plan: SubscriptionPlan | None) -> tuple[Choice, list[str]] | None:
    """(the choice, plans on sale); None once anything is paid, or for a plan the team set (Custom)."""
    from app.onboarding.models import StoreApplication

    if sub is None or plan is None or plan.code not in PLANS or not never_paid(sub):
        return None
    on_sale = await _on_sale(session)
    if not on_sale:
        return None
    row = await session.scalar(select(StoreApplication).where(StoreApplication.tenant_id == sub.tenant_id))
    code = row.plan_code if row is not None and row.plan_code in on_sale else plan.code
    period = row.billing_period if row is not None and row.plan_code else sub.billing_period
    return Choice(code if code in on_sale else on_sale[0], period), on_sale


async def choose(session: AsyncSession, tenant_id: uuid.UUID, plan_code: str, billing_period: str) -> None:
    """Change the choice before paying. Commits."""
    from app.onboarding.models import DRAFT, StoreApplication
    from app.onboarding.rules import established

    if plan_code not in await _on_sale(session):
        raise ValidationError("Choose Basic or Pro.")
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id).with_for_update())
    plan = await session.get(SubscriptionPlan, sub.plan_id) if sub is not None else None
    if await current(session, sub, plan) is None:
        raise ConflictError("Your plan is already set. Message us on WhatsApp and we'll switch it.")
    row = await session.scalar(select(StoreApplication).where(StoreApplication.tenant_id == tenant_id).with_for_update())
    if row is None:
        if await established(session, tenant_id):
            raise ConflictError("Your store is already open. Message us on WhatsApp and we'll switch your plan.")
        row = StoreApplication(tenant_id=tenant_id, status=DRAFT, answers={})
        session.add(row)
    row.plan_code, row.billing_period = plan_code, billing_period
    await session.commit()
