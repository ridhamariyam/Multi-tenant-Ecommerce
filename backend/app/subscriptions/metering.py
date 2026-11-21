"""Metered usage: WhatsApp/SMS messages and AI try-on images.

Before each send or generation the caller reserves units:

    reservation = await reserve(session, tenant_id, "message")
    try:
        await provider.send(...)
    except Exception:
        await release(session, reservation)
        raise

Rules:
- The plan's monthly allowance is used first, then prepaid packs, oldest
  first. Pack credits never expire.
- A brand on trial gets nothing (no allowance, packs refused).
- When nothing is left, reserve() raises QUOTA_EXHAUSTED and the provider is
  never called.
- Each reservation runs in its own short transaction on its own connection,
  holding a row lock on the month's counter (SELECT ... FOR UPDATE), so
  parallel sends can never take more than what is left. It commits before
  the provider is called; a failed call gives the units back (release()).
- Months are keyed "YYYY-MM": a new month is a new counter row, so nothing
  needs resetting.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.error_codes import BillingErrorCode
from app.core.exceptions import PermissionDeniedError
from app.subscriptions.constants import Limit
from app.subscriptions.entitlements import current_period_key, get_entitlements
from app.subscriptions.models import CreditPack, UsageCounter

KINDS = {"message": Limit.MESSAGES, "ai_image": Limit.AI_IMAGES}
LABELS = {"message": "messages", "ai_image": "AI images"}


class QuotaExhaustedError(PermissionDeniedError):
    def __init__(self, kind: str, allowance: int | None, used: int) -> None:
        super().__init__(
            f"This month's {LABELS[kind]} are used up. Buy a pack or upgrade to send more.",
            error_code=BillingErrorCode.QUOTA_EXHAUSTED,
            details=[{"reason": "quota_exhausted", "kind": kind, "allowance": allowance, "used": used}],
        )


@dataclass
class Reservation:
    tenant_id: uuid.UUID
    kind: str
    period: str
    allowance_units: int = 0
    # pack id -> units taken from it
    pack_units: dict[str, int] = field(default_factory=dict)

    @property
    def units(self) -> int:
        return self.allowance_units + sum(self.pack_units.values())

    def to_json(self) -> dict:
        return {"kind": self.kind, "period": self.period, "allowance": self.allowance_units, "packs": self.pack_units}

    @classmethod
    def from_json(cls, tenant_id: uuid.UUID, data: dict) -> "Reservation":
        return cls(tenant_id, data["kind"], data["period"], int(data.get("allowance", 0)), dict(data.get("packs") or {}))


def _own_session(session: AsyncSession) -> AsyncSession:
    """A fresh session on the same database, so reserving never commits the caller's work."""
    return async_sessionmaker(bind=session.bind, expire_on_commit=False)()


async def _counter(s: AsyncSession, tenant_id: uuid.UUID, period: str, kind: str) -> UsageCounter:
    await s.execute(
        insert(UsageCounter)
        .values(id=uuid.uuid4(), tenant_id=tenant_id, period=period, kind=kind, allowance_used=0, pack_used=0)
        .on_conflict_do_nothing(constraint="uq_usage_counters_tenant_period_kind")
    )
    return await s.scalar(
        select(UsageCounter)
        .where(UsageCounter.tenant_id == tenant_id, UsageCounter.period == period, UsageCounter.kind == kind)
        .with_for_update()
    )


async def reserve(
    session: AsyncSession, tenant_id: uuid.UUID, kind: str, units: int = 1, *, now: datetime | None = None
) -> Reservation:
    """Take `units` from this month's allowance, then packs; all or nothing. Commits on its own."""
    if kind not in KINDS or units < 1:
        raise ValueError(f"bad usage kind/units: {kind} {units}")
    period = current_period_key(now)
    async with _own_session(session) as s, s.begin():
        ent = await get_entitlements(s, tenant_id)
        allowance = ent.limit(KINDS[kind])  # None = unlimited (internal/legacy stores)
        counter = await _counter(s, tenant_id, period, kind)  # locked until commit
        used = counter.allowance_used + counter.pack_used
        if ent.trialing:
            raise QuotaExhaustedError(kind, 0, used)
        reservation = Reservation(tenant_id, kind, period)
        if allowance is None:
            reservation.allowance_units = units
        else:
            reservation.allowance_units = min(units, max(allowance - counter.allowance_used, 0))
        remaining = units - reservation.allowance_units
        if remaining:
            packs = (
                await s.scalars(
                    select(CreditPack)
                    .where(CreditPack.tenant_id == tenant_id, CreditPack.kind == kind, CreditPack.credits_used < CreditPack.credits_total)
                    .order_by(CreditPack.purchased_at, CreditPack.id)
                    .with_for_update()
                )
            ).all()
            for pack in packs:
                take = min(remaining, pack.credits_total - pack.credits_used)
                pack.credits_used += take
                reservation.pack_units[str(pack.id)] = take
                remaining -= take
                if not remaining:
                    break
            if remaining:
                raise QuotaExhaustedError(kind, allowance, used)  # rolls back: nothing taken
        counter.allowance_used += reservation.allowance_units
        counter.pack_used += units - reservation.allowance_units
    return reservation


async def release(session: AsyncSession, reservation: Reservation) -> None:
    """Give back a reservation whose send or generation failed. Commits on its own."""
    if reservation.units <= 0:
        return
    async with _own_session(session) as s, s.begin():
        counter = await _counter(s, reservation.tenant_id, reservation.period, reservation.kind)
        packs_back = sum(reservation.pack_units.values())
        counter.allowance_used = max(counter.allowance_used - reservation.allowance_units, 0)
        counter.pack_used = max(counter.pack_used - packs_back, 0)
        for pack_id, n in reservation.pack_units.items():
            pack = await s.scalar(
                select(CreditPack).where(CreditPack.tenant_id == reservation.tenant_id, CreditPack.id == uuid.UUID(pack_id)).with_for_update()
            )
            if pack is not None:
                pack.credits_used = max(pack.credits_used - n, 0)
    reservation.allowance_units, reservation.pack_units = 0, {}


async def used_this_period(session: AsyncSession, tenant_id: uuid.UUID, now: datetime | None = None) -> dict[str, int]:
    rows = (
        await session.execute(
            select(UsageCounter.kind, UsageCounter.allowance_used + UsageCounter.pack_used).where(
                UsageCounter.tenant_id == tenant_id, UsageCounter.period == current_period_key(now)
            )
        )
    ).all()
    return {kind: int(used) for kind, used in rows}


async def pack_credits_left(session: AsyncSession, tenant_id: uuid.UUID) -> dict[str, int]:
    rows = (
        await session.execute(
            select(CreditPack.kind, func.sum(CreditPack.credits_total - CreditPack.credits_used))
            .where(CreditPack.tenant_id == tenant_id)
            .group_by(CreditPack.kind)
        )
    ).all()
    return {kind: int(left or 0) for kind, left in rows}


async def has_room(session: AsyncSession, tenant_id: uuid.UUID, kind: str) -> bool:
    """Whether one more unit could be reserved now (for showing or hiding an option)."""
    ent = await get_entitlements(session, tenant_id)
    if ent.trialing:
        return False
    allowance = ent.limit(KINDS[kind])
    if allowance is None:
        return True
    counter = await session.scalar(
        select(UsageCounter).where(
            UsageCounter.tenant_id == tenant_id, UsageCounter.period == current_period_key(), UsageCounter.kind == kind
        )
    )
    if counter is None or counter.allowance_used < allowance:
        return allowance > 0 or (await pack_credits_left(session, tenant_id)).get(kind, 0) > 0
    return (await pack_credits_left(session, tenant_id)).get(kind, 0) > 0
