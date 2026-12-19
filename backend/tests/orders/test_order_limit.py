"""The monthly order limit is SOFT: shoppers' orders are never refused.

At 80% and at 100% of the month's orders the merchant gets one email each and
the Ecommee team one inbox item each; from 100% the console shows an upgrade
banner (order_limit.notice). Orders past the limit are still accepted.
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


async def _on_basic_with_limit(session, tenant, cap: int) -> None:
    # Each test has its own schema, so lowering Basic's limit here is safe.
    await SubscriptionService(session, tenant.id).change_plan("BASIC", SubscriptionStatus.ACTIVE)
    plan = await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == "BASIC"))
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


async def _team_notes(session, tenant) -> list[str]:
    from app.lifecycle.models import TeamNotification

    return sorted((await session.scalars(
        select(TeamNotification.dedupe_key).where(TeamNotification.tenant_id == tenant.id, TeamNotification.kind == "order_limit")
    )).all())  # fmt: skip


async def test_orders_at_and_over_the_limit_are_accepted_and_the_owner_is_emailed_once(
    session, tenant, customer_auth, order_in
):
    await _on_basic_with_limit(session, tenant, cap=2)

    first = await order_in(customer_auth)  # 50%: nothing yet
    assert await order_limit.notice(session, tenant.id) is None
    assert await _limit_emails(session, tenant) == 0

    second = await order_in(customer_auth)  # 100%: the 101st order on a real Basic store
    third = await order_in(customer_auth)  # over the limit: still placed

    assert first["order_number"] and second["order_number"] and third["order_number"]
    assert await _limit_emails(session, tenant) == 1  # once a month, not once an order
    banner = await order_limit.notice(session, tenant.id)
    assert banner is not None and (banner["used"], banner["limit"]) == (3, 2)
    assert banner["upgrade_plan"] == "PRO"
    assert (await usage(session, tenant.id))[Limit.ORDERS.value] == 3
    notes = await _team_notes(session, tenant)
    assert len(notes) == 1 and notes[0].endswith(":100")  # the Ecommee team hears once


async def test_80_percent_of_the_orders_warns_the_owner_and_the_team(session, tenant, customer_auth, order_in):
    await _on_basic_with_limit(session, tenant, cap=5)

    for _ in range(4):
        await order_in(customer_auth)

    warned = await session.scalar(
        select(func.count()).select_from(OutboxEmail).where(OutboxEmail.tenant_id == tenant.id, OutboxEmail.kind == "order-limit-80")
    )
    assert warned == 1 and await _limit_emails(session, tenant) == 0
    assert await order_limit.notice(session, tenant.id) is None  # no banner before 100%
    notes = await _team_notes(session, tenant)
    assert len(notes) == 1 and notes[0].endswith(":80")


async def test_the_order_limit_is_never_enforced_like_a_hard_limit(session, tenant):
    await _on_basic_with_limit(session, tenant, cap=1)

    with pytest.raises(ValueError):
        await check_limit(session, tenant.id, Limit.ORDERS)
    assert (await get_entitlements(session, tenant.id)).limit(Limit.ORDERS) == 1


async def test_each_plan_has_its_order_limit_and_legacy_brands_none(session, tenant):
    assert await order_limit.notice(session, tenant.id) is None  # no subscription: unrestricted
    await SubscriptionService(session, tenant.id).change_plan("PRO", SubscriptionStatus.ACTIVE)
    assert (await get_entitlements(session, tenant.id)).limit(Limit.ORDERS) == 1000
    await SubscriptionService(session, tenant.id).change_plan("BASIC", SubscriptionStatus.ACTIVE)
    assert (await get_entitlements(session, tenant.id)).limit(Limit.ORDERS) == 100
