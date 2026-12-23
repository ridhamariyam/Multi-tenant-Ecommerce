"""Stage changes, change requests, the team's inbox and salesperson commissions."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.lifecycle import models as m
from app.lifecycle.models import ChangeRequest, Salesperson, StoreSetup, TeamNotification

IST = ZoneInfo("Asia/Kolkata")
COMMISSION_MONTHS = 12
_ORDER = {stage: i for i, stage in enumerate(m.STAGES)}


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _plan_code(session: AsyncSession, tenant_id: uuid.UUID) -> str | None:
    from app.subscriptions.models import BrandSubscription, SubscriptionPlan

    return await session.scalar(
        select(SubscriptionPlan.code)
        .join(BrandSubscription, BrandSubscription.plan_id == SubscriptionPlan.id)
        .where(BrandSubscription.tenant_id == tenant_id)
    )


async def get_setup(session: AsyncSession, tenant_id: uuid.UUID, *, lock: bool = False) -> StoreSetup:
    """The store's lifecycle row, created (Registered) the first time it is needed."""
    from app.subscriptions.constants import PLAN_FREE_REVISIONS

    query = select(StoreSetup).where(StoreSetup.tenant_id == tenant_id)
    if lock:
        query = query.with_for_update()
    row = await session.scalar(query)
    if row is None:
        plan = await _plan_code(session, tenant_id)
        await session.execute(
            insert(StoreSetup)
            .values(id=uuid.uuid4(), tenant_id=tenant_id, stage=m.REGISTERED, free_revisions=PLAN_FREE_REVISIONS.get(plan or "", 1))
            .on_conflict_do_nothing(constraint="uq_store_setups_tenant_id")
        )  # fmt: skip
        row = await session.scalar(query)
    return row


def _advance(setup: StoreSetup, stage: str) -> bool:
    """Move forward only (payments never send a store back a stage)."""
    if _ORDER[stage] <= _ORDER[setup.stage]:
        return False
    setup.stage = stage
    return True


async def start_setup(session: AsyncSession, tenant_id: uuid.UUID, paid_at: datetime | None = None) -> StoreSetup:
    """The setup fee is paid: the team starts building; the deadline follows the plan."""
    from app.subscriptions.constants import PLAN_FREE_REVISIONS, PLAN_SETUP_DAYS

    setup = await get_setup(session, tenant_id, lock=True)
    paid_at = paid_at or _now()
    if _advance(setup, m.IN_SETUP):
        plan = await _plan_code(session, tenant_id) or "BASIC"
        setup.setup_started_at = paid_at
        setup.setup_deadline = paid_at.astimezone(IST).date() + timedelta(days=PLAN_SETUP_DAYS.get(plan, 7))
        setup.free_revisions = PLAN_FREE_REVISIONS.get(plan, setup.free_revisions)
    return setup


async def first_payment(session: AsyncSession, tenant_id: uuid.UUID, paid_at: datetime | None = None) -> StoreSetup:
    """The first month (or year) is paid: the store goes live within 24 hours."""
    setup = await get_setup(session, tenant_id, lock=True)
    if setup.first_paid_at is None:
        setup.first_paid_at = paid_at or _now()
    _advance(setup, m.FIRST_PAYMENT)
    return setup


async def went_live(session: AsyncSession, tenant_id: uuid.UUID, at: datetime | None = None) -> StoreSetup:
    await _start_prepaid_month(session, tenant_id, at)
    setup = await get_setup(session, tenant_id, lock=True)
    if _advance(setup, m.LIVE) or setup.live_at is None:
        setup.live_at = setup.live_at or at or _now()
    return setup


async def _start_prepaid_month(session: AsyncSession, tenant_id: uuid.UUID, at: datetime | None = None) -> None:
    """The first period paid before go-live starts when the store goes live."""
    from app.subscriptions.payments import start_prepaid_plan

    await start_prepaid_plan(session, tenant_id, at)


async def set_stage(session: AsyncSession, tenant_id: uuid.UUID, stage: str) -> StoreSetup:
    """The team sets the stage by hand (any direction); first times are recorded."""
    setup = await get_setup(session, tenant_id, lock=True)
    if stage not in m.STAGES:
        raise ValueError(stage)
    if stage == m.IN_SETUP and setup.setup_started_at is None:
        setup.stage = m.REGISTERED
        setup = await start_setup(session, tenant_id)
    if stage == m.LIVE:  # never earlier: the paid period runs from the live date
        await _start_prepaid_month(session, tenant_id)
        setup = await get_setup(session, tenant_id, lock=True)
    setup.stage = stage
    now = _now()
    if stage == m.REVIEW and (setup.review_at is None or setup.review_answered_at is not None):
        setup.review_at, setup.review_answered_at = now, None  # a new preview: the client's day starts again
    if stage == m.FIRST_PAYMENT and setup.first_paid_at is None:
        setup.first_paid_at = now
    if stage == m.LIVE and setup.live_at is None:
        setup.live_at = now
    return setup


# ---------------------------------------------------- the build, day by day


def _late_days(setup: StoreSetup, today: date) -> int:
    """Whole days the client has kept the preview waiting, past the one day they have for it."""
    if setup.stage != m.REVIEW or setup.review_at is None or setup.review_answered_at is not None:
        return 0
    return max(0, (today - setup.review_at.astimezone(IST).date()).days - 1)


def _client_answered(setup: StoreSetup) -> None:
    """The client asked for a change or approved: the live date moves by the days they were late."""
    from app.core import flags

    if setup.stage != m.REVIEW or setup.review_answered_at is not None or not flags.enabled(flags.PlatformFlag.CLIENT_LINKS):
        return
    if setup.setup_deadline is not None:
        setup.setup_deadline += timedelta(days=_late_days(setup, datetime.now(IST).date()))
    setup.review_answered_at = _now()


async def approve_preview(session: AsyncSession, tenant_id: uuid.UUID, name: str) -> StoreSetup:
    """The client is happy with the preview: the team finishes and tests an order, then goes live."""
    from app.core.exceptions import ConflictError

    setup = await get_setup(session, tenant_id, lock=True)
    if setup.stage != m.REVIEW:
        raise ConflictError("There is no preview waiting for you.")
    _client_answered(setup)
    if setup.approved_at is None or setup.approved_at < setup.review_at:
        setup.approved_at = _now()
        await notify(session, m.NOTE_PREVIEW_APPROVED, tenant_id, f"{name} approved the preview", "Finish, test an order, then make the store live.", key=f"approved:{tenant_id}:{setup.review_at.isoformat()}")  # fmt: skip
    return setup


def timeline(setup: StoreSetup, today: date | None = None) -> dict | None:
    """The build plan: build, client's review, finish and test, live. None before payment and once live.

    In a 7-day build that is days 1 to 4, 5, 6 and 7. A longer (Custom) build only builds for longer.
    """
    if setup.setup_started_at is None or setup.setup_deadline is None or setup.stage == m.LIVE:
        return None
    today = today or datetime.now(IST).date()
    late, start = _late_days(setup, today), setup.setup_started_at.astimezone(IST).date()
    live = setup.setup_deadline + timedelta(days=late)
    approved = setup.approved_at is not None and (setup.review_at is None or setup.approved_at >= setup.review_at)
    review_open = setup.stage == m.REVIEW and setup.review_answered_at is None
    current = 2 if approved else 1 if review_open else 0 if setup.review_at is None else 2
    days = [(start + timedelta(days=1), live - timedelta(days=3)), (live - timedelta(days=2),) * 2, (live - timedelta(days=1),) * 2, (live, live)]
    names = ("We build your store", "You check the preview", "We finish and test an order", "Your store goes live")
    return {
        "expected_live": live,
        "late_days": late,
        "waiting_for_client": review_open,
        "approved": approved,
        "ready_to_build": setup.stage == m.IN_SETUP and setup.build_started_at is None,
        "steps": [
            {"label": name, "from": min(a, b), "to": b, "state": "done" if i < current else "now" if i == current else "next"}
            for i, (name, (a, b)) in enumerate(zip(names, days, strict=True))
        ],
    }


# ------------------------------------------------------------- change requests


async def request_change(
    session: AsyncSession, tenant_id: uuid.UUID, description: str, requested_by: str | None
) -> ChangeRequest:
    """A free revision while any are left; after that charged, quoted before work."""
    setup = await get_setup(session, tenant_id, lock=True)
    _client_answered(setup)
    charged = setup.revisions_used >= setup.free_revisions
    if not charged:
        setup.revisions_used += 1
    change = ChangeRequest(tenant_id=tenant_id, description=description.strip(), charged=charged, requested_by=requested_by)
    session.add(change)
    await session.flush()
    which = "charged: quote before work" if charged else f"free revision {setup.revisions_used} of {setup.free_revisions}"
    await notify(
        session, m.NOTE_CHANGE_REQUEST, tenant_id, f"Change request ({which})", description[:2000],
        key=f"change:{change.id}",
    )  # fmt: skip
    return change


# ------------------------------------------------------------------ team inbox


async def notify(
    session: AsyncSession, kind: str, tenant_id: uuid.UUID | None, title: str, body: str | None = None, *, key: str
) -> bool:
    """Put an item in the team's inbox once per `key`. Returns whether it is new."""
    result = await session.execute(
        insert(TeamNotification)
        .values(id=uuid.uuid4(), kind=kind, tenant_id=tenant_id, title=title[:200], body=body, dedupe_key=key[:200])
        .on_conflict_do_nothing(constraint="uq_team_notifications_dedupe_key")
    )
    return bool(result.rowcount)


async def missed_payment_notices(session: AsyncSession, now: datetime | None = None) -> int:
    """Payments not received: tell the team once per due date, and what happens next.

    Clients billed by hand, and stores that never pause by themselves (Razorpay
    ones too, a day late so a slow renewal is not reported). For the latter the
    team is also emailed, since nothing else will happen on its own.
    """
    from app.notifications.client_notices import payment_missed_team
    from app.subscriptions.constants import SubscriptionStatus
    from app.subscriptions.models import BrandSubscription, SubscriptionPlan
    from app.subscriptions.service import pause_date
    from app.tenants.models import Tenant

    now = now or _now()
    rows = (
        await session.execute(
            select(BrandSubscription, Tenant.name)
            .join(SubscriptionPlan, SubscriptionPlan.id == BrandSubscription.plan_id)
            .join(Tenant, Tenant.id == BrandSubscription.tenant_id)
            .where(
                SubscriptionPlan.code != "PLATFORM",
                BrandSubscription.billing_exempt.is_(False),
                BrandSubscription.paused_at.is_(None),
                BrandSubscription.cancel_at_period_end.is_(False),
                BrandSubscription.status.in_((SubscriptionStatus.ACTIVE.value, SubscriptionStatus.PAST_DUE.value)),
            )
        )
    ).all()
    sent = 0
    for sub, name in rows:
        due = sub.past_due_since if sub.status == SubscriptionStatus.PAST_DUE.value and sub.past_due_since else sub.current_period_end
        if sub.billing_provider == "razorpay":
            if not sub.never_auto_pause or due + timedelta(days=1) > now:
                continue
        elif due >= now:
            continue
        if sub.billing_provider == "manual" and not await _has_paid_plan(session, sub.tenant_id):
            continue  # a plan the team set with no payment ever expected (rolls on by itself)
        pauses = pause_date(sub)
        if pauses is not None:
            then = f"The store pauses by itself on {pauses.astimezone(IST):%d %b %Y}. Give extra days from the client's page if needed."
        else:
            then = "The store stays open: it does not pause by itself. Pause it from the client's page if needed."
        title = f"{name}: payment due {due.astimezone(IST):%d %b %Y} not received"
        new = await notify(
            session, m.NOTE_MISSED_PAYMENT, sub.tenant_id, title,
            f"The paid period has ended and no payment has been recorded. {then}",
            key=f"missed:{sub.tenant_id}:{due:%Y-%m-%d}",
        )  # fmt: skip
        if new and sub.never_auto_pause:
            await payment_missed_team(session, sub.tenant_id, title, due)
        sent += new
    return sent


async def _has_paid_plan(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    from app.subscriptions.models import PlanPayment

    return bool(
        await session.scalar(
            select(func.count()).where(PlanPayment.tenant_id == tenant_id, PlanPayment.kind == "plan")
        )
    )


# ----------------------------------------------------------- commissions


@dataclass
class CommissionLine:
    salesperson_id: uuid.UUID
    salesperson: str
    tenant_id: uuid.UUID
    client: str
    payment_id: uuid.UUID
    receipt_number: str | None
    paid_at: datetime
    payment_amount: int
    commission: int


async def commission_report(session: AsyncSession, month: str) -> list[CommissionLine]:
    """Every client payment in `month` (YYYY-MM, India time) that is owed commission.

    A payment is owed commission when the client has a salesperson and the
    payment falls within 12 months of the client's first payment. The amount is
    fixed per payment: the client's own amount, else the salesperson's, else the platform default.
    """
    from app.subscriptions.entitlements import platform_settings
    from app.subscriptions.models import PlanPayment
    from app.tenants.models import Tenant

    start_local = datetime.strptime(month, "%Y-%m").replace(tzinfo=IST)
    end_local = (start_local + timedelta(days=32)).replace(day=1)
    default = (await platform_settings(session)).default_commission
    first = (
        select(PlanPayment.tenant_id, func.min(PlanPayment.paid_at).label("first_paid"))
        .group_by(PlanPayment.tenant_id)
        .subquery()
    )
    rows = (
        await session.execute(
            select(PlanPayment, StoreSetup, Salesperson, Tenant.name, first.c.first_paid)
            .join(StoreSetup, StoreSetup.tenant_id == PlanPayment.tenant_id)
            .join(Salesperson, Salesperson.id == StoreSetup.salesperson_id)
            .join(Tenant, Tenant.id == PlanPayment.tenant_id)
            .join(first, first.c.tenant_id == PlanPayment.tenant_id)
            .where(PlanPayment.paid_at >= start_local, PlanPayment.paid_at < end_local, StoreSetup.commission_on_hold.is_(False))
            .order_by(Salesperson.name, Tenant.name, PlanPayment.paid_at)
        )
    ).all()
    lines = []
    for payment, setup, person, client, first_paid in rows:
        if payment.paid_at >= _add_months(first_paid, COMMISSION_MONTHS):
            continue
        lines.append(CommissionLine(
            salesperson_id=person.id, salesperson=person.name, tenant_id=payment.tenant_id, client=client,
            payment_id=payment.id, receipt_number=payment.receipt_number, paid_at=payment.paid_at,
            payment_amount=payment.amount,
            commission=commission_for(setup, person, default),
        ))  # fmt: skip
    return lines


def commission_for(setup: StoreSetup, person: Salesperson, default: int) -> int:
    """Per client payment: the client's own amount, else the salesperson's, else the platform default."""
    if setup.commission_amount is not None:
        return setup.commission_amount
    return person.commission_amount if person.commission_amount is not None else default


def _add_months(moment: datetime, months: int) -> datetime:
    month = moment.month - 1 + months
    year, month = moment.year + month // 12, month % 12 + 1
    day = min(moment.day, [31, 29 if year % 4 == 0 and (year % 100 or year % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1])
    return moment.replace(year=year, month=month, day=day)


def deadline_days_left(setup: StoreSetup, today: date | None = None) -> int | None:
    if setup.setup_deadline is None:
        return None
    return (setup.setup_deadline - (today or datetime.now(IST).date())).days
