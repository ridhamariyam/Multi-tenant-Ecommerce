"""Paid extras: what a store may add beside its plan, on the plan's own bill.

An extra costs the same as the plan is paid: by the month, or by the year. What a
store has is in store_addons; what the next period will have is `next_quantity`
(None: the same). A period's payment says which extras it covered, and any it did
not cover ends there, so nothing is ever kept without being paid for, or charged
without the client having approved the amount (app.subscriptions.changes).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.charges.models import ACTIVE, ENDED, StoreAddon
from app.core import flags
from app.core.exceptions import ValidationError
from app.subscriptions.constants import Feature

CUSTOMER_ACCOUNTS, GST_INVOICES, STAFF_LOGIN = "customer_accounts", "gst_invoices", "staff_login"
EMAIL_CAMPAIGNS, PRODUCT_FEED = "email_campaigns", "product_feed"
MAX_STAFF_LOGINS = 20


@dataclass(frozen=True)
class Extra:
    name: str
    text: str
    plans: tuple[str, ...]  # plans that can add it; Custom follows Pro
    feature: Feature | None = None
    flag: flags.PlatformFlag | None = None  # hidden until the feature itself is on
    most: int = 1


EXTRAS: dict[str, Extra] = {
    CUSTOMER_ACCOUNTS: Extra(
        "Customer accounts", "Shoppers sign in with Google or email and see their orders.", ("BASIC",), Feature.CUSTOMER_ACCOUNTS),
    GST_INVOICES: Extra(
        "GST invoices", "Charge GST and give numbered GST invoices with your GSTIN and HSN codes.", ("BASIC",), flag=flags.PlatformFlag.GST_INVOICES),
    STAFF_LOGIN: Extra(
        "Extra staff login", "One more login for your team, with its own permissions.", ("BASIC", "PRO"), Feature.TEAM_ROLES, most=MAX_STAFF_LOGINS),
    EMAIL_CAMPAIGNS: Extra(
        "Email campaigns", "Send offers by email to customers who agreed to receive them.", ("PRO",), Feature.EMAIL_CAMPAIGNS),
    PRODUCT_FEED: Extra(
        "Product feed", "Your products in your Instagram shop and Google Merchant Center.", ("PRO",), Feature.PRODUCT_FEED),
}  # fmt: skip
BASIC_MOST = 1  # Basic may have one extra, of one kind


def _family(plan_code: str) -> str:
    return "BASIC" if plan_code == "BASIC" else "PRO"


def offered(plan_code: str) -> dict[str, Extra]:
    """What this plan can add now (nothing while extras are switched off)."""
    if not flags.enabled(flags.PlatformFlag.PAID_EXTRAS):
        return {}
    return {k: e for k, e in EXTRAS.items() if _family(plan_code) in e.plans and (e.flag is None or flags.enabled(e.flag))}


def check(plan_code: str, wanted: dict[str, int]) -> dict[str, int]:
    """The wanted extras, or why this plan cannot have them."""
    wanted = {k: int(n) for k, n in wanted.items() if int(n) > 0}
    choices = offered(plan_code)
    for key, number in wanted.items():
        if key not in choices:
            raise ValidationError(f"{EXTRAS[key].name if key in EXTRAS else 'This extra'} isn't available on this plan.")
        if number > choices[key].most:
            raise ValidationError(f"You can add up to {choices[key].most} of {choices[key].name}.")
    if _family(plan_code) == "BASIC" and sum(wanted.values()) > BASIC_MOST:
        raise ValidationError("Basic can have one extra. Remove the other one first, or move to Pro.")
    return wanted


async def price(session: AsyncSession, billing_period: str) -> int:
    from app.client_links.prices import items

    return (await items(session))[f"extra:{billing_period}"].amount


async def rows(session: AsyncSession, tenant_id: uuid.UUID, *, lock: bool = False) -> dict[str, StoreAddon]:
    query = select(StoreAddon).where(StoreAddon.tenant_id == tenant_id, StoreAddon.status == ACTIVE, StoreAddon.one_time.is_(False))
    found = (await session.scalars(query.with_for_update() if lock else query)).all()
    return {a.key: a for a in found}


def running(row: StoreAddon, now: datetime | None = None) -> bool:
    """Usable now: one that is being removed works until the period it was paid for ends."""
    now = now or datetime.now(timezone.utc)
    return row.one_time or row.next_quantity != 0 or row.paid_until is None or row.paid_until > now


async def next_period(session: AsyncSession, tenant_id: uuid.UUID, *, from_plan: str | None, plan_code: str) -> dict[str, int]:
    """The extras the next bill for `plan_code` carries. Moving up from Basic leaves them all: Pro includes them."""
    if from_plan is not None and _family(from_plan) != _family(plan_code):
        return {}
    out = {k: a.quantity if a.next_quantity is None else a.next_quantity for k, a in (await rows(session, tenant_id)).items()}
    return {k: n for k, n in out.items() if n > 0}


async def total(session: AsyncSession, wanted: dict[str, int], billing_period: str) -> int:
    count = sum(wanted.values())
    return count * await price(session, billing_period) if count else 0


async def add(session: AsyncSession, tenant_id: uuid.UUID, key: str, quantity: int, *, paid_until: datetime | None, paid: int) -> None:
    """Give (or raise) an extra. `paid`: what was paid for it outside the plan's own bill. Does not commit."""
    row = (await rows(session, tenant_id, lock=True)).get(key)
    if row is None:
        row = StoreAddon(tenant_id=tenant_id, key=key, quantity=quantity, one_time=False, price=0)
        session.add(row)
    row.quantity, row.next_quantity, row.price = quantity, None, row.price + paid
    if paid_until is not None:
        row.paid_until, row.paid_from = paid_until, datetime.now(timezone.utc)
    await session.flush()


async def set_next(session: AsyncSession, tenant_id: uuid.UUID, wanted: dict[str, int]) -> None:
    """What the next period will have; nothing changes in the period already paid for."""
    for key, row in (await rows(session, tenant_id, lock=True)).items():
        number = wanted.get(key, 0)
        row.next_quantity = None if number == row.quantity else min(number, row.quantity)
    await session.flush()


async def end_all(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    for row in (await rows(session, tenant_id, lock=True)).values():
        row.status, row.ended_at = ENDED, datetime.now(timezone.utc)
    await session.flush()


async def period_paid(session: AsyncSession, tenant_id: uuid.UUID, until: datetime, covered: dict[str, int]) -> list[str]:
    """A new period is paid: keep the extras its payment covered, end the rest. Returns what ended unasked."""
    dropped = []
    for key, row in (await rows(session, tenant_id, lock=True)).items():
        if row.paid_until is not None and until <= row.paid_until:
            continue  # the same period reported again, or an older one arriving late
        number = covered.get(key, 0)
        if number > 0:
            row.quantity, row.next_quantity, row.price = number, None, 0
            row.paid_from, row.paid_until = datetime.now(timezone.utc), until
            continue
        if row.next_quantity != 0:
            dropped.append(EXTRAS[key].name if key in EXTRAS else key)
        row.status, row.ended_at = ENDED, datetime.now(timezone.utc)
    await session.flush()
    return dropped


async def tell_dropped(session: AsyncSession, tenant_id: uuid.UUID, dropped: list[str], reference: str) -> None:
    from app.lifecycle import service as lifecycle
    from app.lifecycle.models import NOTE_PAYMENT_PROBLEM

    if dropped:
        await lifecycle.notify(
            session, NOTE_PAYMENT_PROBLEM, tenant_id, f"Extra ended: {', '.join(dropped)}",
            f"Payment {reference} covered the plan but not this extra, so it ended with the old period. If the client paid for it, add it again.",
            key=f"extra-ended:{reference}",
        )  # fmt: skip


async def went_live(session: AsyncSession, tenant_id: uuid.UUID, until: datetime) -> None:
    """Extras paid before the store opened run with the first period."""
    for row in (await rows(session, tenant_id, lock=True)).values():
        if row.paid_until is None:
            row.paid_from, row.paid_until = datetime.now(timezone.utc), until
    await session.flush()
