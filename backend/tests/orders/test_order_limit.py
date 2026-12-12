"""The monthly order limit is SOFT: shoppers' orders are never refused.

Over the limit the order is accepted, the merchant gets one email that month
and the console shows an upgrade banner (order_limit.notice).
"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.notifications.models import OutboxEmail
from app.subscriptions import order_limit
from app.subscriptions.constants import Limit, SubscriptionStatus
from app.subscriptions.entitlements import check_limit, get_entitlements, usage
from app.subscriptions.models import SubscriptionPlan
from app.subscriptions.service import SubscriptionService


async def _on_growth_with_limit(session, tenant, cap: int) -> None:
    await SubscriptionService(session, tenant.id).change_plan("GROWTH", SubscriptionStatus.ACTIVE)
    plan = await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == "GROWTH"))
    plan.monthly_order_limit = cap
    tenant.contact_email = "owner@limit.example.com"
    await session.commit()


async def _limit_emails(session, tenant) -> int:
    return int(
        await session.scalar(
            select(func.count()).select_from(OutboxEmail).where(
                OutboxEmail.tenant_id == tenant.id, OutboxEmail.kind == "order-limit"
            )
        )
    )


async def test_orders_over_the_limit_are_accepted_and_the_owner_is_emailed_once(
    session, tenant, customer_auth, order_in
):
    await _on_growth_with_limit(session, tenant, cap=1)

    first = await order_in(customer_auth)
    assert await order_limit.notice(session, tenant.id) is None
    assert await _limit_emails(session, tenant) == 0

    second = await order_in(customer_auth)  # over the limit: still placed
    third = await order_in(customer_auth)

    assert first["order_number"] and second["order_number"] and third["order_number"]
    assert await _limit_emails(session, tenant) == 1  # once a month, not once an order
    banner = await order_limit.notice(session, tenant.id)
    assert banner is not None and (banner["used"], banner["limit"]) == (3, 1)
    assert banner["upgrade_plan"] is None  # no plan on sale lifts it while only Basic is sold
    assert (await usage(session, tenant.id))[Limit.ORDERS.value] == 3


async def test_the_order_limit_is_never_enforced_like_a_hard_limit(session, tenant):
    await _on_growth_with_limit(session, tenant, cap=1)

    with pytest.raises(ValueError):
        await check_limit(session, tenant.id, Limit.ORDERS)
    assert (await get_entitlements(session, tenant.id)).limit(Limit.ORDERS) == 1


async def test_pro_and_legacy_brands_have_no_order_limit(session, tenant):
    assert await order_limit.notice(session, tenant.id) is None  # no subscription: unrestricted
    await SubscriptionService(session, tenant.id).change_plan("PRO", SubscriptionStatus.ACTIVE)
    assert (await get_entitlements(session, tenant.id)).limit(Limit.ORDERS) is None
