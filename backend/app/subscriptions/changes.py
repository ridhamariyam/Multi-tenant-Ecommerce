"""Changing what a store pays: adding or removing extras, and moving from Basic to Pro.

Razorpay cannot change the amount of an automatic payment approved by UPI, so every
change is a new approval by the client, in this order:

1. The server works out what to pay today and what each later period costs (plan()).
2. The client approves a new automatic payment. Today's amount is taken with the
   approval; the full price starts on `next_at`, never earlier.
3. Only once it is approved does it replace the old one (autopay.link), which is then
   cancelled. Not approved: nothing changes, and the old amount stays.

Moving to Pro has no setup fee. The days left on Basic are taken off the first Pro
payment; if they are worth more than it, they become extra days on Pro instead.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.charges.models import StoreAddon
from app.core import flags
from app.core.config import get_settings
from app.core.exceptions import ConflictError, ValidationError
from app.subscriptions import billing, extras
from app.subscriptions.constants import SubscriptionStatus
from app.subscriptions.models import (
    BrandSubscription,
    PaymentKind,
    PlanPayment,
    PlanRefund,
    SubscriptionPlan,
)
from app.subscriptions.service import (
    add_period,
    in_setup,
    lapsed,
    never_paid,
    plan_by_code,
    with_plan_tax,
)
from app.tenants.models import Tenant

EXTRAS, UPGRADE = "extras", "upgrade"
SMALLEST = 100  # Razorpay's smallest payment (paise); less than this is not charged


@dataclass
class Change:
    kind: str
    plan_code: str
    plan_name: str
    billing_period: str
    extras: dict[str, int]
    next_at: datetime  # the first full payment, and the end of what is paid today
    lines: list[tuple[str, int]] = field(default_factory=list)
    credit: int = 0  # days left on Basic, taken off (paise)
    pay_now: int = 0  # tax included
    tax: int = 0
    recurring: int = 0  # every later period, tax included
    recurring_before_tax: int = 0
    needs_approval: bool = True

    def snapshot(self) -> dict[str, Any]:
        return {"kind": self.kind, "extras": self.extras, "pay_now": self.pay_now, "tax": self.tax, "next_at": self.next_at.isoformat()}


def _share(amount: int, start: datetime, end: datetime, now: datetime, *, up: bool = False) -> int:
    """The part of `amount` for the time left, in whole rupees: a charge is rounded down and a credit up, for the client."""
    if end <= now or end <= start:
        return 0
    left = min((end - now) / (end - start), 1.0)
    rupees = amount * left / 100
    return min(amount, (math.ceil(rupees) if up else int(rupees)) * 100)


async def _ready(session: AsyncSession, tenant_id: uuid.UUID, *, lock: bool = False) -> tuple[BrandSubscription, SubscriptionPlan]:
    query = select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id)
    sub = await session.scalar(query.with_for_update().execution_options(populate_existing=True) if lock else query)
    if sub is None or sub.billing_exempt:
        raise ConflictError("This store is not billed.")
    if never_paid(sub) or in_setup(sub):
        raise ConflictError("You can change this once your store is live.")
    if sub.status == SubscriptionStatus.PAST_DUE.value or lapsed(sub) or sub.current_period_end <= datetime.now(timezone.utc):
        raise ConflictError("Please pay what is due first. You can change your plan after that.")
    if sub.cancel_at_period_end:
        raise ConflictError("Your plan is cancelled. Choose Keep my plan first.")
    if sub.status != SubscriptionStatus.ACTIVE.value:
        raise ConflictError("You can change this after your first payment.")
    return sub, await session.get(SubscriptionPlan, sub.plan_id)


async def unused(session: AsyncSession, tenant_id: uuid.UUID, now: datetime | None = None) -> int:
    """What the days not used yet were paid for: plan periods less refunds, and extras paid separately (paise, before tax)."""
    now = now or datetime.now(timezone.utc)
    paid = (
        await session.execute(
            select(PlanPayment, func.coalesce(func.sum(PlanRefund.amount), 0))
            .outerjoin(PlanRefund, PlanRefund.payment_id == PlanPayment.id)
            .where(
                PlanPayment.tenant_id == tenant_id, PlanPayment.kind == PaymentKind.PLAN.value,
                PlanPayment.awaiting_go_live.is_(False), PlanPayment.period_end > now,
            )
            .group_by(PlanPayment.id)
        )
    ).all()  # fmt: skip
    out = sum(_share(max(0, p.subscription_amount - int(back)), p.period_start, p.period_end, now, up=True) for p, back in paid)
    for row in (await extras.rows(session, tenant_id)).values():
        if row.price and row.paid_from and row.paid_until:
            out += _share(row.price, row.paid_from, row.paid_until, now, up=True)
    return out


async def upgrade(session: AsyncSession, tenant_id: uuid.UUID, billing_period: str, *, lock: bool = False) -> Change:
    if not get_settings().merchant_self_upgrade:
        raise ValidationError("To move to Pro, message us on WhatsApp and we'll switch your plan.")
    sub, current = await _ready(session, tenant_id, lock=lock)
    if current.code != "BASIC":
        raise ConflictError(f"You are on the {current.name} plan.")
    pro = await plan_by_code(session, "PRO")
    if not pro.is_active or not pro.is_public:
        raise ValidationError("Pro isn't on sale right now.")
    now = datetime.now(timezone.utc)
    yearly = billing_period == "yearly"
    first = pro.yearly_price if yearly else pro.monthly_price
    end = add_period(now, billing_period)
    credit = await unused(session, tenant_id, now)
    out = Change(UPGRADE, pro.code, pro.name, billing_period, {}, end, credit=credit)
    out.lines = [(f"First {'year' if yearly else 'month'} of {pro.name}", first)]
    if credit:
        out.lines.append(("Your unused days on Basic", -min(credit, first)))
    due = max(0, first - credit)
    if credit > first:  # worth more than the first payment: the rest becomes days on Pro
        out.next_at = now + (end - now) * (credit / first)
    out.tax, out.pay_now = await with_plan_tax(session, due if due >= SMALLEST else 0)
    out.recurring_before_tax = first
    _, out.recurring = await with_plan_tax(session, first)
    return out


async def change_extras(session: AsyncSession, tenant_id: uuid.UUID, wanted: dict[str, int], *, lock: bool = False) -> Change:
    flags.require_enabled(flags.PlatformFlag.PAID_EXTRAS)
    sub, plan = await _ready(session, tenant_id, lock=lock)
    wanted = extras.check(plan.code, wanted)
    have = await extras.rows(session, tenant_id)
    unit, now = await extras.price(session, sub.billing_period), datetime.now(timezone.utc)
    from app.subscriptions.payments import plan_price

    base, _ = await plan_price(session, tenant_id, plan, sub.billing_period)
    out = Change(EXTRAS, plan.code, plan.name, sub.billing_period, wanted, sub.current_period_end)
    due = 0
    for key, number in wanted.items():
        more = number - (have[key].quantity if key in have else 0)
        if more > 0:
            part = _share(unit * more, sub.current_period_start, sub.current_period_end, now)
            out.lines.append((f"{extras.EXTRAS[key].name}{f' x {more}' if more > 1 else ''}, until {sub.current_period_end:%d %b %Y}", part))
            due += part
    out.tax, out.pay_now = await with_plan_tax(session, due if due >= SMALLEST else 0)
    out.recurring_before_tax = base + unit * sum(wanted.values())
    _, out.recurring = await with_plan_tax(session, out.recurring_before_tax)
    adding = any(n > (have[k].quantity if k in have else 0) for k, n in wanted.items())
    # Removing one from a plan paid by hand needs no approval: the next payment is simply smaller.
    out.needs_approval = adding or sub.billing_provider == "razorpay"
    same = {k: a.quantity if a.next_quantity is None else a.next_quantity for k, a in have.items()}
    if wanted == {k: n for k, n in same.items() if n}:
        raise ConflictError("Nothing to change: your extras are already like this.")
    return out


async def start(session: AsyncSession, tenant: Tenant, change: Change) -> dict[str, Any] | None:
    """The automatic payment to approve, or None when the change is simply saved. The caller made `change` with lock=True. Commits."""
    from app.subscriptions import autopay

    if change.kind == EXTRAS and not change.needs_approval:
        await extras.set_next(session, tenant.id, change.extras)
        await session.commit()
        return None
    plan = await plan_by_code(session, change.plan_code)
    razorpay_plan_id = await billing.priced_plan(session, tenant, plan, change.billing_period, change.recurring_before_tax)
    start_at = int(change.next_at.timestamp())
    # Any other unpaid one is cancelled first, so a store never has two it could approve.
    offer = await autopay.unpaid_offer(session, tenant.id, razorpay_plan_id=razorpay_plan_id, start_at=start_at, first_charge=change.pay_now)
    if offer is None:
        body: dict[str, Any] = {
            "plan_id": razorpay_plan_id, "total_count": billing.TOTAL_CYCLES, "quantity": 1, "customer_notify": 1, "start_at": start_at,
            "notes": {"tenant_id": str(tenant.id), "plan_code": plan.code, "billing_period": change.billing_period, "change": change.kind},
        }  # fmt: skip
        if change.pay_now:
            name = "First Pro payment, less unused days" if change.kind == UPGRADE else "Extras until your next payment"
            body["addons"] = [{"item": {"name": name, "amount": change.pay_now, "currency": plan.currency}}]
        offer = await billing._call("POST", "/subscriptions", body)
    await autopay.remember(
        session, tenant.id, plan.code, change.billing_period, str(offer["id"]), razorpay_plan_id=razorpay_plan_id, first_charge=change.pay_now,
        pay_now=change.pay_now, change=change.snapshot(),
    )  # fmt: skip
    await session.commit()
    return {
        "subscription_id": str(offer["id"]), "key_id": billing._creds().key_id, "plan_code": plan.code, "plan_name": plan.name,
        "amount": change.recurring, "first_charge": change.pay_now, "first_charge_at": change.next_at, "billing_period": change.billing_period,
        "currency": plan.currency,
    }  # fmt: skip


async def approved(session: AsyncSession, sub: BrandSubscription, plan: SubscriptionPlan, change: dict[str, Any], now: datetime) -> bool:
    """The client approved it: apply it. False: the store has changed since, so it no longer fits. Does not commit.

    `sub` still has its old plan, and is locked by the caller.
    """
    next_at = datetime.fromisoformat(change["next_at"])
    wanted = {k: int(n) for k, n in (change.get("extras") or {}).items()}
    current = await session.get(SubscriptionPlan, sub.plan_id)
    if sub.status != SubscriptionStatus.ACTIVE.value or sub.cancel_at_period_end:
        return False
    if change["kind"] == UPGRADE:
        if current.code != "BASIC":
            return False
        await extras.end_all(session, sub.tenant_id)  # Pro includes them
        sub.current_period_start, sub.current_period_end = now, next_at
        return True
    if current.code != plan.code or abs(sub.current_period_end - next_at) > timedelta(days=1):
        return False
    have: dict[str, StoreAddon] = await extras.rows(session, sub.tenant_id, lock=True)
    new = {k: n - (have[k].quantity if k in have else 0) for k, n in wanted.items()}
    new = {k: n for k, n in new.items() if n > 0}
    await extras.set_next(session, sub.tenant_id, wanted)
    before_tax = change["pay_now"] - change.get("tax", 0)
    for key, more in new.items():
        paid = before_tax * more // sum(new.values())
        await extras.add(session, sub.tenant_id, key, wanted[key], paid_until=sub.current_period_end, paid=paid)
    return True
