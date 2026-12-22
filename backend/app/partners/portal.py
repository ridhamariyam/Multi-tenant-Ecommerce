"""What a partner sees: only their own earnings, their customers' plan status, and their network's names.

Never shown to a partner: customers' contact details, orders, sales or
credentials; other partners' earnings, emails, phones or payout details.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.partners.constants import MAX_DIRECT_PARTNERS, REFERRAL_REWARD_L1, REFERRAL_REWARD_L2, REVERSAL, SALES_COMMISSION
from app.partners.models import CommissionContract, CustomerAttribution, LedgerEntry, Partner
from app.partners.service import balances

IST_OFFSET_MINUTES = 330


def short_name(name: str) -> str:
    """'Anu Joseph' -> 'Anu J.': enough to recognise someone you invited, no more."""
    parts = name.split()
    return parts[0] if len(parts) == 1 else f"{parts[0]} {parts[-1][0]}."


async def _sum(session: AsyncSession, partner_id: uuid.UUID, *where) -> int:
    total = await session.scalar(
        select(func.coalesce(func.sum(LedgerEntry.amount), 0)).where(
            LedgerEntry.partner_id == partner_id, LedgerEntry.status.notin_(("rejected",)), *where
        )
    )
    return int(total or 0)


def _plan_status(sub) -> str:
    from app.subscriptions.service import in_setup, lapsed, never_paid

    if sub is None:
        return "unknown"
    if in_setup(sub):
        return "in setup"
    if never_paid(sub):
        return "not paid yet"
    if lapsed(sub):
        return "paused"
    if sub.cancel_at_period_end:
        return "cancelled"
    return "active" if sub.status == "ACTIVE" else sub.status.lower()


async def overview(session: AsyncSession, partner: Partner) -> dict:
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    by_status = await balances(session, partner.id)
    # A cancelled earning and its reversal both carry status 'reversed' and sum to zero.
    total = sum(v for k, v in by_status.items() if k not in ("rejected", "reversed"))
    customers = await customers_list(session, partner)
    children = await session.scalar(select(func.count()).where(Partner.parent_id == partner.id))
    return {
        "total_earnings": total,
        "this_month": await _sum(session, partner.id, LedgerEntry.created_at >= month_start, LedgerEntry.status != "reversed"),
        "sales_commissions": await _sum(session, partner.id, LedgerEntry.kind == SALES_COMMISSION, LedgerEntry.status != "reversed"),
        "referral_rewards": await _sum(session, partner.id, LedgerEntry.kind.in_((REFERRAL_REWARD_L1, REFERRAL_REWARD_L2)), LedgerEntry.status != "reversed"),
        "pending": by_status.get("pending", 0) + by_status.get("approved", 0),
        "available": by_status.get("available", 0),
        "processing": by_status.get("processing", 0),
        "paid": by_status.get("paid", 0),
        "direct_customers": len(customers),
        "active_customers": sum(1 for c in customers if c["subscription_status"] == "active"),
        "cancelled_customers": sum(1 for c in customers if c["subscription_status"] in ("cancelled", "paused")),
        "direct_partners": int(children or 0),
        "invite_slots_left": max(0, MAX_DIRECT_PARTNERS - int(children or 0)),
        "history": await history(session, partner.id),
    }


async def history(session: AsyncSession, partner_id: uuid.UUID, months: int = 12) -> list[dict]:
    """Earnings per month (India time), oldest first, for the chart. Reversed earnings count as nothing."""
    local = func.timezone("Asia/Kolkata", LedgerEntry.created_at)
    rows = (
        await session.execute(
            select(func.to_char(local, "YYYY-MM").label("month"), func.coalesce(func.sum(LedgerEntry.amount), 0))
            .where(LedgerEntry.partner_id == partner_id, LedgerEntry.status.notin_(("rejected", "reversed")), LedgerEntry.kind != REVERSAL)
            .group_by("month")
        )
    ).all()
    got = {m: int(v) for m, v in rows}
    now = datetime.now(timezone.utc)
    out = []
    year, month = now.year, now.month
    for _ in range(months):
        key = f"{year:04d}-{month:02d}"
        out.append({"month": key, "amount": got.get(key, 0)})
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return list(reversed(out))


async def customers_list(session: AsyncSession, partner: Partner) -> list[dict]:
    from app.subscriptions.models import BrandSubscription
    from app.tenants.models import Tenant

    rows = (
        await session.execute(
            select(CustomerAttribution, Tenant.name, BrandSubscription, CommissionContract)
            .join(Tenant, Tenant.id == CustomerAttribution.tenant_id)
            .outerjoin(BrandSubscription, BrandSubscription.tenant_id == CustomerAttribution.tenant_id)
            .outerjoin(CommissionContract, CommissionContract.tenant_id == CustomerAttribution.tenant_id)
            .where(CustomerAttribution.partner_id == partner.id, CustomerAttribution.status != "void")
            .order_by(CustomerAttribution.created_at.desc())
        )
    ).all()
    out = []
    for attribution, business, sub, contract in rows:
        paid_months = earned = 0
        if contract is not None:
            paid_months = int(await session.scalar(
                select(func.count()).where(LedgerEntry.contract_id == contract.id, LedgerEntry.kind == SALES_COMMISSION,
                                           LedgerEntry.partner_id == partner.id, LedgerEntry.status != "reversed")
            ) or 0)  # fmt: skip
            earned = await _sum(session, partner.id, LedgerEntry.contract_id == contract.id, LedgerEntry.status != "reversed")
        out.append({
            "business_name": business,
            "plan": contract.plan_code if contract else None,
            "registered_at": attribution.created_at,
            "status": attribution.status,  # pending until the first payment is verified
            "subscription_status": _plan_status(sub) if attribution.status == "confirmed" else "awaiting payment",
            "monthly_commission": contract.monthly_commission if contract else 0,
            "paid_commission_months": paid_months,
            "months_left": max(0, contract.commission_months - paid_months) if contract and contract.ended_at is None else 0,
            "total_earned": earned,
        })  # fmt: skip
    return out


async def network(session: AsyncSession, partner: Partner) -> dict:
    """Two levels down: names, join dates, customers they brought, and the rewards *this* partner got from them."""

    async def node(child: Partner, depth: int) -> dict:
        customers = int(await session.scalar(
            select(func.count()).where(CustomerAttribution.partner_id == child.id, CustomerAttribution.status == "confirmed")
        ) or 0)  # fmt: skip
        kind = REFERRAL_REWARD_L1 if depth == 1 else REFERRAL_REWARD_L2
        reward = int(await session.scalar(
            select(func.coalesce(func.sum(LedgerEntry.amount), 0))
            .join(CommissionContract, CommissionContract.id == LedgerEntry.contract_id)
            .where(LedgerEntry.partner_id == partner.id, LedgerEntry.kind == kind, CommissionContract.partner_id == child.id,
                   LedgerEntry.status.notin_(("rejected", "reversed")))
        ) or 0)  # fmt: skip
        out = {"name": short_name(child.name), "joined_at": child.created_at, "status": child.status, "customers": customers,
               "rewards_to_you": reward, "slot": child.invite_slot}  # fmt: skip
        if depth == 1:
            grandchildren = (await session.scalars(select(Partner).where(Partner.parent_id == child.id).order_by(Partner.created_at))).all()
            out["partners"] = [await node(g, 2) for g in grandchildren]
        return out

    children = (await session.scalars(select(Partner).where(Partner.parent_id == partner.id).order_by(Partner.invite_slot))).all()
    return {"slots": MAX_DIRECT_PARTNERS, "slots_left": max(0, MAX_DIRECT_PARTNERS - len(children)), "partners": [await node(c, 1) for c in children]}


async def ledger(session: AsyncSession, partner: Partner, kinds: tuple[str, ...] | None = None) -> list[dict]:
    from app.tenants.models import Tenant

    query = (
        select(LedgerEntry, Tenant.name)
        .outerjoin(Tenant, Tenant.id == LedgerEntry.tenant_id)
        .where(LedgerEntry.partner_id == partner.id)
        .order_by(LedgerEntry.created_at.desc())
        .limit(500)
    )
    if kinds:
        query = query.where(LedgerEntry.kind.in_(kinds))
    return [
        {
            "id": e.id, "kind": e.kind, "amount": e.amount, "status": e.status, "period_number": e.period_number,
            "customer": name, "created_at": e.created_at, "hold_until": e.hold_until, "note": e.note,
        }
        for e, name in (await session.execute(query)).all()
    ]  # fmt: skip
