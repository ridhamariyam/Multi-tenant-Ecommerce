"""The sign-up payment: the one-time setup fee and the first period, together.

Sign-up takes both in one Razorpay order on the platform's own account
(Basic ₹500 + ₹699 = ₹1,199; Pro ₹500 + ₹1,499 = ₹1,999; Custom: the
brand's own quote, e.g. ₹9,999 + ₹1,999 = ₹11,998), plus the platform's plan
tax (0% by default). It is recorded as one plan payment with the setup fee and
the subscription kept apart. The period is prepaid: it starts when the store
goes live (payments.start_prepaid_plan), so build and review days are not billed.

Every order is kept in signup_orders, so:

- a second click reuses the brand's open order instead of making another
  (one OPEN order per brand, enforced by a partial unique index, and the brand's
  subscription row is locked while the order is chosen);
- a payment is recognised by its order id, whether or not Razorpay copied the
  order's notes onto the payment;
- the browser's confirm call, the webhook and the reconciliation job all go
  through process_payment, which locks the order row, so whichever arrives first
  records the payment and the others find it done;
- money that arrives after the brand has already paid (an old order paid in
  another tab) is kept as DUPLICATE for the team to refund: it never becomes a
  second sign-up payment, setup fee, receipt or partner commission, and it is
  never dropped silently.

Orders made before signup_orders existed are recognised from Razorpay's own
copy of the order (its notes), and adopted on first sight. Orders with the old
purpose "setup_fee" (the setup fee alone) are still honoured.

A payment is recorded only once proven: the checkout signature (confirm only),
and Razorpay's records of the payment (this order, the exact amount, INR,
captured).
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.error_codes import BillingErrorCode, PaymentErrorCode
from app.core.exceptions import ConflictError, ServiceUnavailableError, ValidationError
from app.subscriptions import billing
from app.subscriptions.constants import CUSTOM_PLAN
from app.subscriptions.models import BrandSubscription, PaymentKind, PlanPayment, SignupOrder
from app.subscriptions.service import plan_by_code, with_plan_tax
from app.tenants.models import Tenant

logger = logging.getLogger(__name__)

PURPOSE = "signup"  # setup fee + first period
LEGACY_PURPOSE = "setup_fee"  # the setup fee alone (orders made before 19 Dec 2026)
PURPOSES = (PURPOSE, LEGACY_PURPOSE)
SIGN_UP_PLANS = ("BASIC", "PRO", CUSTOM_PLAN)
SIGN_UP_PERIOD = "monthly"
OPEN, PAID, DUPLICATE, SUPERSEDED = "OPEN", "PAID", "DUPLICATE", "SUPERSEDED"
# The reconciliation job asks Razorpay about orders this old or younger, not more often than this.
RECONCILE_WINDOW = timedelta(days=30)
RECONCILE_EVERY = timedelta(minutes=10)
RECONCILE_GRACE = timedelta(minutes=5)  # leave the browser and the webhook time first
DUPLICATE_MESSAGE = (
    "We had already received your sign-up payment, so this second payment was not used. "
    "The Ecommee team will refund it; nothing more is needed from you."
)


class AlreadyPaid(ConflictError):
    pass


async def _subscription(session: AsyncSession, tenant_id: uuid.UUID, *, lock: bool = False) -> BrandSubscription | None:
    query = select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id)
    return await session.scalar(query.with_for_update() if lock else query)


async def already_paid(session: AsyncSession, tenant_id: uuid.UUID, sub: BrandSubscription | None) -> bool:
    """Whether the brand's sign-up payment (or, before 19 Dec 2026, its setup fee) is in."""
    if sub is not None and sub.setup_fee_paid_at is not None:
        return True
    paid = await session.scalar(
        select(SignupOrder.id).where(SignupOrder.tenant_id == tenant_id, SignupOrder.status == PAID).limit(1)
    )
    return paid is not None


async def _prices(session: AsyncSession, tenant: Tenant, sub: BrandSubscription | None, plan_code: str, billing_period: str):
    """(plan, period price, setup fee) for this brand's sign-up, refusing what it may not buy."""
    from app.subscriptions.payments import plan_price

    if plan_code not in SIGN_UP_PLANS:
        raise ValidationError("Choose Basic or Pro.")
    if billing_period not in ("monthly", "yearly"):
        raise ValidationError("Choose monthly or yearly billing.")
    plan = await plan_by_code(session, plan_code)
    if plan.code == CUSTOM_PLAN:
        # A Custom price is quoted per brand: only a brand the team put on Custom pays it.
        if sub is None or sub.plan_id != plan.id:
            raise ValidationError("Choose Basic or Pro.")
        first, setup = await plan_price(session, tenant.id, plan, billing_period)
        if not plan.is_active or first <= 0:
            raise ValidationError("Your Custom plan has no price yet. Message us on WhatsApp.")
        return plan, first, setup
    first = plan.yearly_price if billing_period == "yearly" else plan.monthly_price
    if not plan.is_active or not plan.is_public or plan.setup_fee <= 0 or first <= 0:
        raise ValidationError("Choose one of the listed plans.")
    return plan, first, plan.setup_fee


def _checkout(row: SignupOrder, plan_name: str) -> dict[str, Any]:
    return {
        "order_id": row.razorpay_order_id,
        "key_id": billing._creds().key_id,
        "amount": row.amount,
        "currency": row.currency,
        "plan_code": row.plan_code,
        "billing_period": row.billing_period,
        "setup_fee": row.setup_fee,
        "first_month": row.subscription_amount,  # the first period's price (a year's, for yearly)
        "label": f"{plan_name}: {'one-time setup + ' if row.setup_fee else ''}first {'year' if row.billing_period == 'yearly' else 'month'}",
    }


async def _settled(session: AsyncSession, tenant_id: uuid.UUID, sub: BrandSubscription | None, setup_fee: int) -> bool:
    """Whether what an order pays for is already paid: an order without a setup fee pays only the first period."""
    from app.subscriptions.payments import first_period_paid

    if setup_fee > 0:
        return await already_paid(session, tenant_id, sub)
    return await first_period_paid(session, tenant_id)


async def start_checkout(
    session: AsyncSession, tenant: Tenant, plan_code: str, billing_period: str = SIGN_UP_PERIOD, *, before_go_live: bool = False
) -> dict[str, Any]:
    """The Razorpay order for the brand's sign-up payment: its open one if the terms still match, else a new one.

    before_go_live: paid from Plan & billing before the store is open. A brand whose
    setup fee is already in then pays its first period alone.
    """
    sub = await _subscription(session, tenant.id, lock=True)  # one checkout at a time per brand
    period_only = before_go_live and sub is not None and sub.setup_fee_paid_at is not None
    if await _settled(session, tenant.id, sub, 0 if period_only else 1):
        raise AlreadyPaid("Your sign-up payment is already received.", error_code=BillingErrorCode.ALREADY_PAID)
    plan, first, setup = await _prices(session, tenant, sub, plan_code, billing_period)
    if not period_only:
        from app.subscriptions.payments import note_not_open_yet

        await note_not_open_yet(session, tenant.id)
    if period_only:
        from app.subscriptions.payments import quote

        setup = (await quote(session, tenant.id, plan.code, billing_period)).setup_fee  # 0, or a dearer plan's difference
    _, amount = await with_plan_tax(session, setup + first)

    open_row = await session.scalar(
        select(SignupOrder).where(SignupOrder.tenant_id == tenant.id, SignupOrder.status == OPEN).with_for_update()
    )
    if open_row is not None:
        # Paid in another tab while this one waited? Then record it, not a new order.
        for payment in await _captured_payments(open_row.razorpay_order_id):
            await process_payment(session, open_row.razorpay_order_id, payment, via="reconcile")
        await session.flush()
        if open_row.status != OPEN:
            await session.commit()
            raise AlreadyPaid("Your sign-up payment is already received.", error_code=BillingErrorCode.ALREADY_PAID)
        same = (open_row.plan_code, open_row.billing_period, open_row.amount, open_row.setup_fee) == (
            plan.code, billing_period, amount, setup,
        )  # fmt: skip
        if same:
            await session.commit()
            return _checkout(open_row, plan.name)
        # Another plan or period: Razorpay keeps the old order payable, so it stays watched.
        open_row.status = SUPERSEDED
        await session.flush()

    tax = amount - setup - first
    row = SignupOrder(
        id=uuid.uuid4(), tenant_id=tenant.id, plan_code=plan.code, billing_period=billing_period, amount=amount,
        setup_fee=setup, subscription_amount=first, tax_amount=tax, currency="INR", razorpay_order_id="pending", status=OPEN,
    )  # fmt: skip
    created = await billing._call(
        "POST",
        "/orders",
        {
            "amount": amount,
            "currency": "INR",
            "receipt": f"signup-{row.id.hex[:20]}",
            # Also kept here (signup_orders); the notes are Razorpay's copy, for the dashboard and older code.
            "notes": {
                "purpose": PURPOSE, "tenant_id": str(tenant.id), "plan_code": plan.code,
                "billing_period": billing_period, "setup_fee": str(setup), "subscription": str(first),
            },
        },
    )  # fmt: skip
    row.razorpay_order_id = str(created["id"])
    session.add(row)
    await session.commit()
    return _checkout(row, plan.name)


async def _captured_payments(order_id: str) -> list[dict[str, Any]]:
    """Razorpay's captured payments on an order (empty when Razorpay cannot be reached)."""
    try:
        listed = await billing._call("GET", f"/orders/{order_id}/payments")
    except ServiceUnavailableError:
        return []
    return [p for p in (listed.get("items") or []) if isinstance(p, dict) and p.get("status") == "captured"]


def _signature_ok(order_id: str, payment_id: str, signature: str) -> bool:
    expected = hmac.new(billing._creds().key_secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def _problem(row: SignupOrder, payment: dict[str, Any]) -> str | None:
    """Why this payment cannot pay this order (None when it can)."""
    if str(payment.get("order_id")) != row.razorpay_order_id:
        return "payment is for another order"
    if int(payment.get("amount") or -1) != row.amount:
        return "amount does not match the order"
    if str(payment.get("currency") or "").upper() != row.currency:
        return "currency does not match"
    if str(payment.get("status")) != "captured":
        return "payment is not captured yet"
    return None


async def _adopt(session: AsyncSession, order_id: str) -> SignupOrder | None:
    """An order made before signup_orders existed, read from Razorpay's copy (None if not a sign-up order)."""
    order = await billing._call("GET", f"/orders/{order_id}")  # unreachable: raises, so the caller retries
    notes = order.get("notes") if isinstance(order.get("notes"), dict) else {}
    if notes.get("purpose") not in PURPOSES:
        return None
    try:
        tenant_id = uuid.UUID(str(notes.get("tenant_id")))
    except ValueError:
        return None
    if await session.get(Tenant, tenant_id) is None:
        return None
    amount = int(order.get("amount") or 0)
    if amount <= 0:
        return None
    legacy = notes.get("purpose") == LEGACY_PURPOSE
    setup = amount if legacy else min(amount, int(notes.get("setup_fee") or 0))
    subscription = 0 if legacy else min(amount - setup, int(notes.get("subscription") or 0))
    row = SignupOrder(
        id=uuid.uuid4(), tenant_id=tenant_id, plan_code=str(notes.get("plan_code") or "BASIC")[:30],
        billing_period=str(notes.get("billing_period") or SIGN_UP_PERIOD) if notes.get("billing_period") in ("monthly", "yearly") else SIGN_UP_PERIOD,
        amount=amount, setup_fee=setup, subscription_amount=subscription, tax_amount=amount - setup - subscription,
        currency=str(order.get("currency") or "INR").upper()[:3], razorpay_order_id=order_id, status=SUPERSEDED,
    )  # fmt: skip
    session.add(row)
    await session.flush()
    return await session.scalar(select(SignupOrder).where(SignupOrder.id == row.id).with_for_update())


async def _record(session: AsyncSession, row: SignupOrder, payment: dict[str, Any], paid_at: datetime) -> PlanPayment:
    from app.lifecycle.go_live import is_live
    from app.subscriptions.payments import record_charge, record_payment

    if row.subscription_amount > 0:
        what = "setup fee and first period" if row.setup_fee else "first period"
        return await record_payment(
            session, row.tenant_id, plan_code=row.plan_code, billing_period=row.billing_period, amount=row.amount,
            paid_at=paid_at, reference=str(payment["id"]), provider="razorpay",
            note=f"Paid online before going live: {what}", setup_fee_amount=row.setup_fee,
            prepaid=not await is_live(session, row.tenant_id),  # made live while the client was paying: starts now
        )  # fmt: skip
    return await record_charge(
        session, row.tenant_id, kind=PaymentKind.SETUP_FEE, amount=row.amount, paid_at=paid_at,
        reference=str(payment["id"]), provider="razorpay", note="Paid online at sign-up",
    )  # fmt: skip


async def _keep_duplicate(session: AsyncSession, row: SignupOrder, payment: dict[str, Any], paid_at: datetime, via: str) -> None:
    """Money for a sign-up the brand had already paid: kept for the team, never recorded as a payment."""
    from app.core.observability import send_alert
    from app.subscriptions.audit import record_platform_event

    row.status, row.razorpay_payment_id, row.paid_at, row.paid_via = DUPLICATE, str(payment["id"])[:64], paid_at, via
    await session.flush()
    summary = f"Second sign-up payment {payment['id']} of Rs {row.amount / 100:.2f} received; refund it in Razorpay"
    await record_platform_event(
        session, "system", "billing.duplicate_signup_payment", "signup_order", str(row.id), summary,
        {"order": row.razorpay_order_id, "payment": str(payment["id"]), "amount": row.amount, "via": via},
        tenant_id=row.tenant_id,
    )  # fmt: skip
    logger.warning("duplicate sign-up payment", extra={"tenant_id": str(row.tenant_id), "payment": str(payment["id"])})
    await send_alert(f"duplicate-signup:{payment['id']}", f"Ecommee billing: {summary} (brand {row.tenant_id}).")


async def process_payment(
    session: AsyncSession,
    order_id: str,
    payment: dict[str, Any],
    *,
    via: str,
    tenant_id: uuid.UUID | None = None,
) -> tuple[str, str | None, uuid.UUID | None]:
    """Apply one captured payment on a sign-up order: (outcome, reason, tenant). Does not commit.

    outcome: "applied" (recorded as the sign-up payment), "duplicate" (this payment
    was already handled), "duplicate_payment" (money for a sign-up already paid:
    kept for refund), "rejected" (does not pay this order), "ignored" (not a sign-up order).
    tenant_id: the brand that must own the order (the confirm call's), if any.
    """
    row = await session.scalar(select(SignupOrder).where(SignupOrder.razorpay_order_id == order_id).with_for_update())
    if row is None:
        row = await _adopt(session, order_id)
        if row is None:
            return "ignored", "not a sign-up order", None
    if tenant_id is not None and row.tenant_id != tenant_id:
        return "rejected", "order is for another brand", row.tenant_id
    if row.razorpay_payment_id is not None and row.razorpay_payment_id == str(payment.get("id")):
        return "duplicate", None, row.tenant_id
    problem = _problem(row, payment)
    if problem:
        return "rejected", problem, row.tenant_id
    created = payment.get("created_at")
    paid_at = datetime.fromtimestamp(int(created), timezone.utc) if isinstance(created, (int, float)) else datetime.now(timezone.utc)

    sub = await _subscription(session, row.tenant_id, lock=True)  # serialises against other orders of this brand
    seen = await session.scalar(
        select(PlanPayment.id).where(PlanPayment.provider == "razorpay", PlanPayment.reference == str(payment["id"]))
    )
    if seen is not None:  # recorded before signup_orders existed
        row.status, row.razorpay_payment_id, row.paid_at, row.paid_via, row.plan_payment_id = PAID, str(payment["id"])[:64], paid_at, via, seen
        return "duplicate", None, row.tenant_id
    if row.status in (PAID, DUPLICATE) or await _settled(session, row.tenant_id, sub, row.setup_fee):
        if row.status in (PAID, DUPLICATE):
            # A second payment on one order (Razorpay normally refuses it): still money received.
            from app.core.observability import send_alert

            logger.error("second payment on a sign-up order", extra={"order": order_id, "payment": str(payment["id"])})
            await send_alert(f"second-on-order:{payment['id']}", f"Ecommee billing: payment {payment['id']} on already-paid order {order_id}; refund it in Razorpay.")
            return "rejected", "order already paid by another payment", row.tenant_id
        await _keep_duplicate(session, row, payment, paid_at, via)
        return "duplicate_payment", "sign-up already paid: kept for refund", row.tenant_id

    recorded = await _record(session, row, payment, paid_at)
    row.status, row.razorpay_payment_id, row.paid_at, row.paid_via, row.plan_payment_id = PAID, str(payment["id"])[:64], paid_at, via, recorded.id
    # Any other open order of this brand is no longer the one to pay (still watched, for refunds).
    await session.execute(
        update(SignupOrder)
        .where(SignupOrder.tenant_id == row.tenant_id, SignupOrder.status == OPEN, SignupOrder.id != row.id)
        .values(status=SUPERSEDED)
    )
    await session.flush()
    return "applied", None, row.tenant_id


async def confirm_checkout(session: AsyncSession, tenant_id: uuid.UUID, *, order_id: str, payment_id: str, signature: str) -> None:
    if not _signature_ok(order_id, payment_id, signature):
        raise ValidationError("The payment could not be verified.", error_code=PaymentErrorCode.INVALID_SIGNATURE)
    payment = await billing._call("GET", f"/payments/{payment_id}")
    outcome, reason, _ = await process_payment(session, order_id, payment, via="confirm", tenant_id=tenant_id)
    await session.commit()
    if outcome in ("applied", "duplicate"):
        return
    if outcome == "duplicate_payment":
        raise ConflictError(DUPLICATE_MESSAGE, error_code=BillingErrorCode.DUPLICATE_PAYMENT)
    raise ValidationError(f"The payment could not be verified: {reason}.", error_code=PaymentErrorCode.VERIFICATION_FAILED)


async def apply_webhook_payment(session: AsyncSession, entity: dict[str, Any]) -> tuple[str, str | None, uuid.UUID | None]:
    """A captured payment event on a sign-up order: (outcome, reason, tenant). The caller commits."""
    if not entity.get("order_id") or not entity.get("id"):
        return "rejected", "payment has no order", None
    outcome, reason, tenant_id = await process_payment(session, str(entity["order_id"]), entity, via="webhook")
    if outcome == "duplicate_payment":
        return "applied", reason, tenant_id
    return outcome, reason, tenant_id


async def is_signup_order(session: AsyncSession, order_id: str) -> bool:
    return (await session.scalar(select(SignupOrder.id).where(SignupOrder.razorpay_order_id == order_id))) is not None


async def reconcile(session: AsyncSession, now: datetime | None = None, limit: int = 50) -> dict[str, int]:
    """Record captured payments whose confirm call and webhook never arrived (the scheduler runs this)."""
    now = now or datetime.now(timezone.utc)
    rows = (
        await session.scalars(
            select(SignupOrder)
            .where(
                SignupOrder.status.in_((OPEN, SUPERSEDED)),
                SignupOrder.created_at > now - RECONCILE_WINDOW,
                SignupOrder.created_at < now - RECONCILE_GRACE,
                (SignupOrder.last_checked_at.is_(None)) | (SignupOrder.last_checked_at < now - RECONCILE_EVERY),
            )
            .order_by(SignupOrder.created_at)
            .limit(limit)
        )
    ).all()
    counts = {"checked": 0, "applied": 0, "duplicate_payment": 0}
    for order_id in [r.razorpay_order_id for r in rows]:
        try:
            payments = await billing._call("GET", f"/orders/{order_id}/payments")
        except ServiceUnavailableError:
            payments = {}  # unreachable (or unknown order): looked at again next round
        for payment in [p for p in (payments.get("items") or []) if isinstance(p, dict) and p.get("status") == "captured"]:
            outcome, _, _ = await process_payment(session, order_id, payment, via="reconcile")
            if outcome in counts:
                counts[outcome] += 1
        await session.execute(update(SignupOrder).where(SignupOrder.razorpay_order_id == order_id).values(last_checked_at=now))
        await session.commit()
        counts["checked"] += 1
    return counts


async def duplicates(session: AsyncSession, *, include_resolved: bool = False) -> list[SignupOrder]:
    query = select(SignupOrder).where(SignupOrder.status == DUPLICATE)
    if not include_resolved:
        query = query.where(SignupOrder.resolved_at.is_(None))
    return list((await session.scalars(query.order_by(SignupOrder.paid_at.desc()))).all())


async def resolve_duplicate(
    session: AsyncSession, row_id: uuid.UUID, *, resolution: str, actor: str, reference: str | None, note: str | None
) -> SignupOrder:
    """The team dealt with a duplicate payment (refunded it in Razorpay, or kept it by agreement). Does not commit."""
    from app.core.exceptions import NotFoundError

    row = await session.scalar(select(SignupOrder).where(SignupOrder.id == row_id).with_for_update())
    if row is None or row.status != DUPLICATE:
        raise NotFoundError("No duplicate payment with that id")
    if row.resolved_at is not None:
        raise ConflictError("This duplicate payment is already settled.")
    if resolution not in ("refunded", "kept"):
        raise ValidationError("Choose refunded or kept.")
    if resolution == "refunded" and not (reference or "").strip():
        raise ValidationError("Give the Razorpay refund id.")
    row.resolution, row.resolution_reference, row.resolution_note = resolution, (reference or "").strip()[:100] or None, note
    row.resolved_at, row.resolved_by = datetime.now(timezone.utc), actor[:255]
    await session.flush()
    return row
