"""Automatic payments (Razorpay subscriptions) matched to their brand, whoever reports them first.

Three things can report one: the browser (confirm), Razorpay's signed message
(webhook) and the regular check (reconcile, every 10 minutes). All go through
link(), under a lock on the brand's subscription row, so the first one wins and
the others change nothing. Each payment is recorded once, by its payment id.

The Razorpay account is shared with other apps: only a subscription carrying
Ecommee's own notes (tenant_id and plan_code) is ours. Money that is ours but
cannot be matched goes to the team's inbox and email.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ConflictError, ServiceUnavailableError
from app.subscriptions import billing
from app.subscriptions.constants import SubscriptionStatus
from app.subscriptions.models import BrandSubscription, SubscriptionCheckout, SubscriptionPlan
from app.subscriptions.service import add_period, grant_allowance
from app.tenants.models import Tenant

logger = logging.getLogger(__name__)

OPEN, LINKED, DUPLICATE, CLOSED = "OPEN", "LINKED", "DUPLICATE", "CLOSED"
ENDED = "ENDED"  # link(): it was the brand's subscription and no longer is
WATCH = timedelta(days=30)
CHECK_EVERY = timedelta(minutes=10)
GRACE = timedelta(minutes=5)  # leave the browser and the webhook time first
DUPLICATE_MESSAGE = (
    "Your plan was already paid, so this second automatic payment was stopped. "
    "The Ecommee team will refund anything it charged; nothing more is needed from you."
)


@dataclass
class Linked:
    state: str  # LINKED | DUPLICATE | ENDED
    subscription: BrandSubscription
    cancel: str | None = None  # a Razorpay subscription to stop once this is committed


def notes_of(entity: dict[str, Any]) -> dict[str, Any]:
    notes = entity.get("notes")
    return notes if isinstance(notes, dict) else {}


def _moment(value: Any) -> datetime | None:
    return datetime.fromtimestamp(int(value), timezone.utc) if value else None


async def tell_team(session: AsyncSession, key: str, title: str, body: str, tenant_id: uuid.UUID | None = None) -> None:
    """One inbox item and one email per key. The caller commits."""
    from app.core.observability import send_alert
    from app.lifecycle import service as lifecycle
    from app.lifecycle.models import NOTE_PAYMENT_PROBLEM
    from app.notifications.client_notices import billing_alert_team

    if await lifecycle.notify(session, NOTE_PAYMENT_PROBLEM, tenant_id, title, body, key=f"billing:{key}"):
        logger.warning("billing needs the team", extra={"key": key, "tenant_id": str(tenant_id)})
        await billing_alert_team(session, tenant_id, key, title, body)
        await send_alert(f"billing:{key}", f"Ecommee billing: {title}. {body}")


async def remember(session: AsyncSession, tenant_id: uuid.UUID, plan_code: str, billing_period: str, subscription_id: str, *,
    razorpay_plan_id: str | None = None, first_charge: int | None = None, pay_now: int = 0, change: dict[str, Any] | None = None,
) -> None:  # fmt: skip
    await session.execute(
        insert(SubscriptionCheckout)
        .values(
            id=uuid.uuid4(), tenant_id=tenant_id, plan_code=plan_code, billing_period=billing_period,
            razorpay_subscription_id=subscription_id, status=OPEN, razorpay_plan_id=razorpay_plan_id, first_charge=first_charge,
            pay_now=pay_now, change=change,
        )
        .on_conflict_do_nothing(constraint="uq_subscription_checkouts_razorpay_subscription_id")
    )  # fmt: skip


async def find(session: AsyncSession, subscription_id: str, notes: dict[str, Any]) -> tuple[SubscriptionCheckout | None, str | None]:
    """The brand's record of this subscription, made from Razorpay's notes if it is missing.

    (None, None): another app's. (None, reason): Ecommee's, but no brand or plan matches.
    """
    query = select(SubscriptionCheckout).where(SubscriptionCheckout.razorpay_subscription_id == subscription_id)
    row = await session.scalar(query)
    if row is not None:
        return row, None
    if not notes.get("tenant_id") or not notes.get("plan_code"):
        return None, None
    try:
        tenant_id = uuid.UUID(str(notes["tenant_id"]))
    except ValueError:
        return None, None
    if await session.get(Tenant, tenant_id) is None:
        return None, "no such store"
    if await session.scalar(select(BrandSubscription.id).where(BrandSubscription.tenant_id == tenant_id)) is None:
        return None, "the store has no plan record"
    if await session.scalar(select(SubscriptionPlan.id).where(SubscriptionPlan.code == str(notes["plan_code"]))) is None:
        return None, "no such plan"
    period = "yearly" if notes.get("billing_period") == "yearly" else "monthly"
    await remember(session, tenant_id, str(notes["plan_code"]), period, subscription_id)
    return await session.scalar(query), None


async def _adopt(session: AsyncSession, now: datetime, tenant_id: uuid.UUID | None = None) -> None:
    """Keep a record of automatic payments made before this table existed, from Razorpay's own list."""
    recent = await billing._call("GET", f"/subscriptions?count=100&from={int((now - WATCH).timestamp())}")
    for item in [i for i in (recent.get("items") or []) if isinstance(i, dict) and i.get("id")]:
        notes = notes_of(item)
        if tenant_id is not None and str(notes.get("tenant_id")) != str(tenant_id):
            continue
        row, problem = await find(session, str(item["id"]), notes)
        if row is None and problem and int(item.get("paid_count") or 0) > 0:
            await tell_unmatched(session, str(item["id"]), {}, problem)


async def release_failed(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    """Before a client pays again after a failed renewal: make sure the old automatic payment can't charge too.

    Razorpay is asked for its state now. Still retrying: refused. Given up: it is cancelled
    first, and the store keeps its late date (and pause date). Commits when it lets go of one.
    """
    subscription = await session.scalar(
        select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id).with_for_update().execution_options(populate_existing=True)
    )
    remote_id = subscription.external_subscription_id
    if subscription.status != SubscriptionStatus.PAST_DUE.value or subscription.billing_provider != "razorpay" or not remote_id:
        return
    remote = await billing._call("GET", f"/subscriptions/{remote_id}")
    status = str(remote.get("status") or "").lower()
    if status == "pending":
        subscription.autopay_halted_at = None
        await session.commit()
        raise ConflictError("Razorpay is still trying your automatic payment, so please don't pay again. Check that your UPI or card has enough money.")
    if status != "halted" and status not in billing._TERMINAL_REMOTE_STATES:  # it went through after all
        row, _ = await find(session, remote_id, notes_of(remote))
        if row is not None:
            await _check(session, row)
        raise ConflictError("Your payment has already gone through. Refresh this page to see your plan.")
    now = datetime.now(timezone.utc)
    # Let go of it before cancelling: Razorpay's "cancelled" message must not close the store.
    subscription.billing_provider = "offline"
    subscription.external_subscription_id = None
    subscription.provider_event_at = None
    subscription.autopay_halted_at = subscription.autopay_halted_at or now
    subscription.past_due_since = subscription.past_due_since or now
    await session.flush()
    if status == "halted" and not await stop(remote_id, tenant_id):
        await session.rollback()
        raise ServiceUnavailableError("We couldn't start the payment just now. Nothing was charged. Please try again in a few minutes.")
    await session.execute(update(SubscriptionCheckout).where(SubscriptionCheckout.razorpay_subscription_id == remote_id).values(status=LINKED, stopped_at=now))
    await session.commit()


async def unpaid_offer(
    session: AsyncSession, tenant_id: uuid.UUID, *, razorpay_plan_id: str, start_at: int | None, first_charge: int
) -> dict[str, Any] | None:
    """Before a new automatic payment is made: the unpaid one to use again, if it charges exactly the same.

    Any other unpaid one is cancelled at Razorpay, so a brand never has two it could pay.
    One already paid without us being told is applied instead of offering another.
    Keeps a lock on the brand's subscription until the caller commits.
    """
    running = await session.scalar(
        select(BrandSubscription.external_subscription_id).where(BrandSubscription.tenant_id == tenant_id).with_for_update()
    )
    await _adopt(session, datetime.now(timezone.utc), tenant_id)
    rows = (
        await session.scalars(
            select(SubscriptionCheckout)
            .where(SubscriptionCheckout.tenant_id == tenant_id, SubscriptionCheckout.status == OPEN)
            .order_by(SubscriptionCheckout.created_at.desc())
        )
    ).all()
    again: dict[str, Any] | None = None
    for row in rows:
        if row.razorpay_subscription_id == running:  # the plan being paid now; a plan change replaces it once paid
            row.status, row.linked_at = LINKED, datetime.now(timezone.utc)
            continue
        remote = await billing._call("GET", f"/subscriptions/{row.razorpay_subscription_id}")
        status = str(remote.get("status") or "").lower()
        if status in billing._TERMINAL_REMOTE_STATES:
            row.status, row.stopped_at = CLOSED, datetime.now(timezone.utc)
        elif status != "created":
            await _check(session, row)
            await session.commit()
            raise ConflictError("Your payment has already gone through. Refresh this page to see your plan.")
        elif (
            again is None and row.razorpay_plan_id == razorpay_plan_id and row.first_charge == first_charge
            and (remote.get("start_at") or None) == start_at
        ):
            again = remote
        elif await stop(row.razorpay_subscription_id, tenant_id):
            row.status, row.stopped_at = CLOSED, datetime.now(timezone.utc)
        # Not stopped: it stays watched, and if it is ever paid the second one is stopped.
    return again


async def link(session: AsyncSession, row: SubscriptionCheckout, *, start_at: Any, via: str) -> Linked:
    """Make this the brand's subscription, unless it already is, was, or the brand is already paying. Does not commit."""
    subscription = await session.scalar(
        select(BrandSubscription).where(BrandSubscription.tenant_id == row.tenant_id).with_for_update().execution_options(populate_existing=True)
    )
    await session.refresh(row, with_for_update=True)
    remote_id = row.razorpay_subscription_id
    if subscription.external_subscription_id == remote_id:
        if row.status != LINKED:
            row.status, row.linked_at, row.linked_via = LINKED, datetime.now(timezone.utc), via
        return Linked(LINKED, subscription)
    if row.status == LINKED:
        return Linked(ENDED, subscription)
    if row.status == DUPLICATE:
        return Linked(DUPLICATE, subscription)

    plan = await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == row.plan_code))
    now = datetime.now(timezone.utc)
    if row.change and row.change.get("kind"):
        return await _link_change(session, row, subscription, plan, now, via)
    first_charge = _moment(start_at)
    waiting = first_charge is not None and first_charge > now
    by_razorpay = subscription.billing_provider == "razorpay" and bool(subscription.external_subscription_id)
    same = subscription.plan_id == plan.id and subscription.billing_period == row.billing_period
    paying = (
        by_razorpay and same and not subscription.cancel_at_period_end
        and subscription.status in (SubscriptionStatus.ACTIVE.value, SubscriptionStatus.TRIALING.value)
    )
    paid_already = not waiting and subscription.plan_id == plan.id and billing.paid_period_running(subscription, now)
    if paying or paid_already:
        row.status, row.linked_via = DUPLICATE, via
        return Linked(DUPLICATE, subscription, cancel=remote_id)

    previous = subscription.external_subscription_id if by_razorpay else None
    # Autopay set up before a paid period ends (its first charge at that end): the period stays as paid.
    keep_paid = (
        waiting and subscription.plan_id == plan.id and billing.paid_period_running(subscription, now)
        and subscription.current_period_end >= first_charge - timedelta(days=1)
    )
    subscription.plan_id = plan.id
    subscription.pending_plan_id = None
    subscription.billing_provider = "razorpay"
    subscription.billing_period = row.billing_period
    subscription.provider_event_at = None  # ordering is per Razorpay subscription
    subscription.external_subscription_id = remote_id
    subscription.cancel_at_period_end = False
    subscription.past_due_since = subscription.autopay_halted_at = None
    subscription.trial_used = True
    if keep_paid:
        subscription.status = SubscriptionStatus.ACTIVE.value
    else:
        subscription.status = (SubscriptionStatus.TRIALING if waiting else SubscriptionStatus.ACTIVE).value
        subscription.current_period_start = now
        subscription.current_period_end = first_charge if waiting else add_period(now, row.billing_period)
    row.status, row.linked_at, row.linked_via = LINKED, now, via
    await session.flush()
    await grant_allowance(session, row.tenant_id, plan, subscription.current_period_start)
    return Linked(LINKED, subscription, cancel=previous)


async def _link_change(
    session: AsyncSession, row: SubscriptionCheckout, subscription: BrandSubscription, plan: SubscriptionPlan, now: datetime, via: str
) -> Linked:
    """An approved change (app.subscriptions.changes): it replaces the running automatic payment, which is then stopped."""
    from app.subscriptions import changes

    remote_id = row.razorpay_subscription_id
    if not await changes.approved(session, subscription, plan, row.change, now):
        row.status, row.linked_via = DUPLICATE, via  # the store has changed since: this one is stopped
        return Linked(DUPLICATE, subscription, cancel=remote_id)
    previous = subscription.external_subscription_id if subscription.billing_provider == "razorpay" else None
    subscription.plan_id, subscription.pending_plan_id = plan.id, None
    subscription.billing_provider, subscription.billing_period = "razorpay", row.billing_period
    subscription.external_subscription_id, subscription.provider_event_at = remote_id, None
    subscription.trial_used = True
    row.status, row.linked_at, row.linked_via = LINKED, now, via
    await session.flush()
    if row.change["kind"] == changes.UPGRADE:
        await grant_allowance(session, row.tenant_id, plan, subscription.current_period_start)
    return Linked(LINKED, subscription, cancel=previous)


def not_started(row: SubscriptionCheckout | None, start: datetime | None, at: datetime | None = None) -> bool:
    """A change's automatic payment before its first full period: Razorpay's dates are for that later period.

    `at`: when Razorpay said so. A message can arrive days late, so its own time counts, not ours.
    """
    at = at or datetime.now(timezone.utc)
    return bool(row is not None and row.change and row.change.get("kind") and start and start > at + timedelta(hours=1))


async def take_pay_now(session: AsyncSession, row: SubscriptionCheckout, payment: dict[str, Any], paid_at: datetime) -> bool:
    """Record the amount taken with a change's approval, once. False: this payment is something else. Does not commit."""
    from app.subscriptions import changes
    from app.subscriptions.models import PaymentKind
    from app.subscriptions.payments import record_charge as one_time
    from app.subscriptions.payments import record_payment

    reference = str(payment.get("id") or "")
    if not row.pay_now or not reference:
        return False
    if row.paid_now_reference is not None:
        return row.paid_now_reference == reference
    if int(payment.get("amount") or 0) != row.pay_now or paid_at > datetime.fromisoformat(row.change["next_at"]) - timedelta(hours=1):
        return False
    row.paid_now_reference = reference[:100]
    if row.change["kind"] == changes.UPGRADE:
        await record_payment(
            session, row.tenant_id, plan_code=row.plan_code, billing_period=row.billing_period, amount=row.pay_now, paid_at=paid_at, reference=reference,
            provider="razorpay", activate=False, setup_fee_amount=0, period_start=min(row.linked_at or paid_at, paid_at),
            period_end=datetime.fromisoformat(row.change["next_at"]), covered={}, note="Moved to Pro, less the unused days on Basic",
        )  # fmt: skip
    else:
        await one_time(session, row.tenant_id, kind=PaymentKind.EXTRA, amount=row.pay_now, paid_at=paid_at, reference=reference, provider="razorpay",
                       note="Extras until the next plan payment")  # fmt: skip
    return True


async def fetch_pay_now(session: AsyncSession, row: SubscriptionCheckout | None) -> None:
    """Ask Razorpay for the payment taken with an approval, and record it. The regular check tries again. Commits."""
    if row is None or row.status not in (LINKED, DUPLICATE) or not row.pay_now or row.paid_now_reference is not None:
        return
    row_id = row.id
    try:
        invoices = await _paid_invoices(row.razorpay_subscription_id)
    except (AppError, ServiceUnavailableError):
        return
    row = await session.scalar(select(SubscriptionCheckout).where(SubscriptionCheckout.id == row_id).with_for_update().execution_options(populate_existing=True))
    for invoice in invoices:
        payment = {"id": str(invoice["payment_id"]), "amount": int(invoice["amount_paid"])}
        if row.status == DUPLICATE:
            row.paid_now_reference = payment["id"][:100]
            await tell_duplicate(session, row, payment)
        elif await take_pay_now(session, row, payment, _moment(invoice.get("paid_at")) or datetime.now(timezone.utc)):
            break
    await session.commit()


async def covers(session: AsyncSession, subscription_id: str | None) -> tuple[SubscriptionCheckout | None, dict[str, int]]:
    """The record of an automatic payment, and the extras each of its full payments is for."""
    row = await session.scalar(select(SubscriptionCheckout).where(SubscriptionCheckout.razorpay_subscription_id == str(subscription_id)))
    return row, dict((row.change or {}).get("extras") or {}) if row is not None else {}


async def record_charge(
    session: AsyncSession, *, tenant_id: uuid.UUID, plan_code: str, billing_period: str, payment: dict[str, Any],
    start: datetime | None, end: datetime | None, paid_at: datetime, subscription_id: str | None = None,
) -> None:  # fmt: skip
    """Money Razorpay took, into the payment ledger: once per payment id, whatever reports it."""
    from app.subscriptions.payments import record_payment

    row, covered = await covers(session, subscription_id)
    if row is not None and await take_pay_now(session, row, payment, paid_at):
        return
    if not (start and end and end > start):
        start, end = paid_at, add_period(paid_at, billing_period)
    await record_payment(
        session, tenant_id, plan_code=plan_code, billing_period=billing_period, amount=int(payment["amount"]), paid_at=paid_at,
        reference=str(payment["id"]), provider="razorpay", activate=False, period_start=start, period_end=end, covered=covered,
    )  # fmt: skip


def money(event: str, payment: dict[str, Any]) -> bool:
    return event == "subscription.charged" and bool(payment.get("id")) and int(payment.get("amount") or 0) > 0


async def stop(subscription_id: str | None, tenant_id: uuid.UUID | None) -> bool:
    """Stop a replaced, second or unpaid automatic payment at Razorpay. If it fails, the regular check tries again."""
    if not subscription_id:
        return False
    try:
        await billing._call("POST", f"/subscriptions/{subscription_id}/cancel", {"cancel_at_cycle_end": 0})
    except (AppError, ServiceUnavailableError):
        logger.error("could not cancel subscription %s for tenant %s", subscription_id, tenant_id)
        return False
    return True


def _rupees(payment: dict[str, Any]) -> str:
    return f"Rs {int(payment.get('amount') or 0) / 100:.2f}"


async def tell_unmatched(session: AsyncSession, subscription_id: str, payment: dict[str, Any], reason: str) -> None:
    await tell_team(
        session, f"unmatched:{payment.get('id') or subscription_id}", f"A payment{' of ' + _rupees(payment) if payment.get('amount') else ''} could not be matched to a store",
        f"Razorpay payment {payment.get('id') or '(see Razorpay)'} on automatic payment {subscription_id}: {reason}. Check it in Razorpay, then record or refund it.",
    )  # fmt: skip


async def tell_duplicate(session: AsyncSession, row: SubscriptionCheckout, payment: dict[str, Any]) -> None:
    await tell_team(
        session, f"duplicate:{payment['id']}", f"A client paid twice: refund {_rupees(payment)}",
        f"Razorpay payment {payment['id']} came from a second automatic payment, which we stop. Refund it in Razorpay.",
        row.tenant_id,
    )  # fmt: skip


async def tell_ended(session: AsyncSession, row: SubscriptionCheckout, payment: dict[str, Any]) -> None:
    await tell_team(
        session, f"ended:{payment['id']}", f"{_rupees(payment)} received for a plan that had ended",
        f"Razorpay payment {payment['id']} is recorded, but the store's plan was already cancelled or replaced, so nothing was reopened. "
        "Refund it, or put the store back on its plan.",
        row.tenant_id,
    )  # fmt: skip


# ---------------------------------------------------------------- the regular check


async def _paid_invoices(subscription_id: str) -> list[dict[str, Any]]:
    listed = await billing._call("GET", f"/invoices?subscription_id={subscription_id}&count=100")
    return [
        i for i in (listed.get("items") or [])
        if isinstance(i, dict) and i.get("status") == "paid" and i.get("payment_id") and int(i.get("amount_paid") or 0) > 0
    ]  # fmt: skip


async def _check(session: AsyncSession, row: SubscriptionCheckout) -> int:
    """Bring one subscription up to date with Razorpay: how many payments were newly recorded."""
    from app.subscriptions.models import PlanPayment

    remote = await billing._call("GET", f"/subscriptions/{row.razorpay_subscription_id}")
    status = str(remote.get("status") or "").lower()
    start_at = _moment(remote.get("start_at"))
    invoices = await _paid_invoices(row.razorpay_subscription_id) if int(remote.get("paid_count") or 0) > 0 or status == "active" or row.pay_now else []
    authorised = bool(invoices) or status == "active" or (status == "authenticated" and start_at is not None and start_at > datetime.now(timezone.utc))
    if not authorised:
        if status in billing._TERMINAL_REMOTE_STATES and row.status == OPEN:
            row.status = CLOSED
        return 0
    if status in billing._TERMINAL_REMOTE_STATES and row.status == OPEN:
        state, subscription, cancel = ENDED, None, None  # paid, then ended, and nobody told us
        row.status = CLOSED
    else:
        linked = await link(session, row, start_at=remote.get("start_at"), via="reconcile")
        state, subscription, cancel = linked.state, linked.subscription, linked.cancel
    known = set((await session.scalars(select(PlanPayment.reference).where(
        PlanPayment.provider == "razorpay", PlanPayment.reference.in_([str(i["payment_id"]) for i in invoices])
    ))).all())  # fmt: skip
    recorded = 0
    for invoice in sorted(invoices, key=lambda i: int(i.get("paid_at") or 0)):
        payment = {"id": str(invoice["payment_id"]), "amount": int(invoice["amount_paid"])}
        if payment["id"] in known:
            continue
        if state == DUPLICATE:
            await tell_duplicate(session, row, payment)
            continue
        start, end = _moment(invoice.get("billing_start")), _moment(invoice.get("billing_end"))
        await record_charge(
            session, tenant_id=row.tenant_id, plan_code=row.plan_code, billing_period=row.billing_period, payment=payment,
            start=start, end=end, paid_at=_moment(invoice.get("paid_at")) or datetime.now(timezone.utc),
            subscription_id=row.razorpay_subscription_id,
        )  # fmt: skip
        recorded += 1
        if state == ENDED:
            await tell_ended(session, row, payment)
    if state == LINKED and status == "active" and invoices:
        start, end = _moment(remote.get("current_start")), _moment(remote.get("current_end"))
        if start and end and end > start and not not_started(row, start) and (recorded or end > subscription.current_period_end):
            subscription.status = SubscriptionStatus.ACTIVE.value
            subscription.past_due_since = subscription.autopay_halted_at = None
            subscription.current_period_start, subscription.current_period_end = start, end
    if state == LINKED and status in ("pending", "halted"):  # Razorpay's message about the failure never came
        if subscription.status != SubscriptionStatus.PAST_DUE.value:
            subscription.status, subscription.past_due_since = SubscriptionStatus.PAST_DUE.value, datetime.now(timezone.utc)
        subscription.autopay_halted_at = (subscription.autopay_halted_at or datetime.now(timezone.utc)) if status == "halted" else None
    row_id, tenant_id = row.id, row.tenant_id
    await session.execute(update(SubscriptionCheckout).where(SubscriptionCheckout.id == row_id).values(last_checked_at=datetime.now(timezone.utc)))
    await session.commit()
    await stop(cancel, tenant_id)
    return recorded


async def _make_sure_stopped(session: AsyncSession, row: SubscriptionCheckout) -> None:
    """A second or replaced automatic payment must really have ended at Razorpay."""
    remote = await billing._call("GET", f"/subscriptions/{row.razorpay_subscription_id}")
    ended = str(remote.get("status") or "").lower() in billing._TERMINAL_REMOTE_STATES
    if ended or await stop(row.razorpay_subscription_id, row.tenant_id):
        row.stopped_at = datetime.now(timezone.utc)
    else:
        await tell_team(
            session, f"stop:{row.razorpay_subscription_id}", "An old automatic payment could not be stopped",
            f"Cancel {row.razorpay_subscription_id} in Razorpay (Subscriptions), or this client can be charged twice.", row.tenant_id,
        )  # fmt: skip


async def reconcile(session: AsyncSession, now: datetime | None = None, limit: int = 50) -> dict[str, int]:
    """Record automatic payments that neither the browser nor Razorpay's message reported.

    Looks at payment windows of the last 30 days not authorised yet, and at stores on
    automatic payment whose paid period is over without a renewal having been reported.
    """
    now = now or datetime.now(timezone.utc)
    counts = {"checked": 0, "applied": 0, "failed": 0}
    try:
        await _adopt(session, now)
    except (AppError, ServiceUnavailableError):
        await session.rollback()
    await session.commit()

    not_lately = (SubscriptionCheckout.last_checked_at.is_(None)) | (SubscriptionCheckout.last_checked_at < now - CHECK_EVERY)
    waiting = select(SubscriptionCheckout.id).where(
        SubscriptionCheckout.status == OPEN, SubscriptionCheckout.created_at > now - WATCH, SubscriptionCheckout.created_at < now - GRACE, not_lately,
    )  # fmt: skip
    overdue = (
        select(SubscriptionCheckout.id)
        .join(BrandSubscription, BrandSubscription.external_subscription_id == SubscriptionCheckout.razorpay_subscription_id)
        .where(BrandSubscription.billing_provider == "razorpay", BrandSubscription.current_period_end < now - timedelta(hours=1), not_lately)
    )
    current = select(BrandSubscription.id).where(BrandSubscription.external_subscription_id == SubscriptionCheckout.razorpay_subscription_id)
    leftover = select(SubscriptionCheckout.id).where(
        SubscriptionCheckout.stopped_at.is_(None), not_lately,
        (SubscriptionCheckout.status == DUPLICATE) | ((SubscriptionCheckout.status == LINKED) & ~current.exists()),
    )  # fmt: skip
    # Approved changes whose own payment is not recorded yet (its message or the browser said nothing of it).
    unrecorded = select(SubscriptionCheckout.id).where(
        SubscriptionCheckout.status.in_((LINKED, DUPLICATE)), SubscriptionCheckout.pay_now > 0, SubscriptionCheckout.paid_now_reference.is_(None),
        SubscriptionCheckout.created_at > now - WATCH, not_lately,
    )  # fmt: skip
    for row_id in (await session.scalars(unrecorded.limit(limit))).all():
        await fetch_pay_now(session, await session.get(SubscriptionCheckout, row_id, populate_existing=True))
    to_stop = set((await session.scalars(leftover.limit(limit))).all())
    ids = [*to_stop, *(await session.scalars(waiting.order_by(SubscriptionCheckout.created_at).limit(limit))).all(), *(await session.scalars(overdue.limit(limit))).all()]
    for row_id in ids:
        try:
            row = await session.get(SubscriptionCheckout, row_id, populate_existing=True)
            if row_id in to_stop:
                await _make_sure_stopped(session, row)
            else:
                counts["applied"] += await _check(session, row)
        except ServiceUnavailableError:
            await session.rollback()  # Razorpay unreachable: looked at again next round
        except Exception:  # noqa: BLE001 - one store's problem must not stop the others being checked
            await session.rollback()
            counts["failed"] += 1
            logger.exception("automatic payment check failed", extra={"checkout": str(row_id)})
        await session.execute(update(SubscriptionCheckout).where(SubscriptionCheckout.id == row_id).values(last_checked_at=now))
        await session.commit()
        counts["checked"] += 1
    return counts
