"""One-time payments on Ecommee's own Razorpay account, for anything that isn't a plan period.

The same rules as the sign-up payment (app.subscriptions.setup_fee): every order is
kept, a second click reuses the open one, the webhook, the browser and the regular
check all go through process(), which locks the order, and money for something
already paid is kept for the team to refund, never recorded twice.

What each purpose does with its money is a Handler, registered by the module that
owns it. The order carries the prices the client saw, so a later price change
never alters what a payment was for.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.charges.models import (
    ACTIVE,
    DUPLICATE,
    ENDED,
    OPEN,
    PAID,
    SUPERSEDED,
    ChargeOrder,
    StoreAddon,
)
from app.core.error_codes import BillingErrorCode, PaymentErrorCode
from app.core.exceptions import ConflictError, ServiceUnavailableError, ValidationError
from app.subscriptions import billing

logger = logging.getLogger(__name__)

CLIENT_LINK, BUILD, DOMAIN, TEMPLATE, WALLET = "client_link", "build", "domain", "template", "whatsapp"
WINDOW, EVERY, GRACE = timedelta(days=30), timedelta(minutes=10), timedelta(minutes=5)


@dataclass(frozen=True)
class Handler:
    """settled: is this already paid for? apply: do what was paid for, returning the store. Neither commits."""

    settled: Callable[[AsyncSession, ChargeOrder], Awaitable[bool]]
    apply: Callable[[AsyncSession, ChargeOrder, str, datetime], Awaitable[uuid.UUID]]


def handler(purpose: str) -> Handler:
    from app.charges import build, purchases
    from app.client_links import register
    from app.whatsapp import wallet

    return {
        CLIENT_LINK: register.HANDLER, BUILD: build.HANDLER, DOMAIN: purchases.DOMAIN_HANDLER, TEMPLATE: purchases.TEMPLATE_HANDLER,
        WALLET: wallet.HANDLER,
    }[purpose]  # fmt: skip


class AlreadyPaid(ConflictError):
    pass


def _already() -> AlreadyPaid:
    return AlreadyPaid("Your payment is already received.", error_code=BillingErrorCode.ALREADY_PAID)


def checkout(row: ChargeOrder, label: str) -> dict[str, Any]:
    return {"order_id": row.razorpay_order_id, "key_id": billing._creds().key_id, "amount": row.amount, "currency": row.currency, "label": label}


async def _captured(order_id: str) -> list[dict[str, Any]]:
    listed = await billing._call("GET", f"/orders/{order_id}/payments")
    return [p for p in (listed.get("items") or []) if isinstance(p, dict) and p.get("status") == "captured"]


async def start(
    session: AsyncSession, *, purpose: str, amount: int, tax: int, details: dict, label: str,
    tenant_id: uuid.UUID | None = None, link_id: uuid.UUID | None = None,
) -> dict[str, Any]:  # fmt: skip
    """The Razorpay order to pay: the open one when nothing changed, else a new one. Commits.

    The caller holds a lock on the owner (the link, or the store's subscription), so one runs at a time.
    """
    query = select(ChargeOrder).where(ChargeOrder.status == OPEN, ChargeOrder.purpose == purpose)
    query = query.where(ChargeOrder.link_id == link_id) if link_id else query.where(ChargeOrder.tenant_id == tenant_id, ChargeOrder.link_id.is_(None))
    row = await session.scalar(query.with_for_update())
    if row is not None:
        try:  # paid in another tab, or its webhook is late: record that instead of asking again
            for payment in await _captured(row.razorpay_order_id):
                await process(session, row.razorpay_order_id, payment, via="reconcile")
        except ServiceUnavailableError:
            pass  # creating an order below fails the same way if Razorpay is down
        if row.status != OPEN:
            await session.commit()
            raise _already()
        if (row.amount, row.details) == (amount, details):
            await session.commit()
            return checkout(row, label)
        row.status = SUPERSEDED
        await session.flush()
    row = ChargeOrder(
        id=uuid.uuid4(), purpose=purpose, amount=amount, tax_amount=tax, details=details, tenant_id=tenant_id, link_id=link_id, status=OPEN,
        razorpay_order_id="",
    )  # fmt: skip
    created = await billing._call(
        "POST", "/orders",
        {"amount": amount, "currency": "INR", "receipt": f"charge-{row.id.hex[:20]}", "notes": {"purpose": purpose, "charge_id": str(row.id)}},
    )  # fmt: skip
    row.razorpay_order_id = str(created["id"])
    session.add(row)
    await session.commit()
    return checkout(row, label)


def _problem(row: ChargeOrder, payment: dict[str, Any]) -> str | None:
    if str(payment.get("order_id")) != row.razorpay_order_id:
        return "payment is for another order"
    if int(payment.get("amount") or -1) != row.amount:
        return "amount does not match the order"
    if str(payment.get("currency") or "").upper() != row.currency:
        return "currency does not match"
    if str(payment.get("status")) != "captured":
        return "payment is not captured yet"
    return None


async def is_order(session: AsyncSession, order_id: str) -> bool:
    return (await session.scalar(select(ChargeOrder.id).where(ChargeOrder.razorpay_order_id == order_id))) is not None


async def process(
    session: AsyncSession, order_id: str, payment: dict[str, Any], *, via: str, tenant_id: uuid.UUID | None = None
) -> tuple[str, str | None, uuid.UUID | None]:
    """Apply one captured payment: (outcome, reason, store). Does not commit.

    outcome: applied, duplicate (this payment was handled before), duplicate_payment
    (already paid: kept for refund), rejected, or ignored (not one of these orders).
    """
    row = await session.scalar(select(ChargeOrder).where(ChargeOrder.razorpay_order_id == order_id).with_for_update())
    if row is None:
        return "ignored", "not a one-time order", None
    if tenant_id is not None and row.tenant_id != tenant_id:
        return "rejected", "order is for another store", row.tenant_id
    payment_id = str(payment.get("id") or "")
    if payment_id and row.razorpay_payment_id == payment_id:
        return "duplicate", None, row.tenant_id
    problem = _problem(row, payment) or (None if payment_id else "payment has no id")
    if problem:
        return "rejected", problem, row.tenant_id
    if row.status in (PAID, DUPLICATE):  # a second payment on one order: Razorpay normally refuses it
        await _tell_duplicate(session, row, payment_id)
        return "duplicate_payment", "order already paid by another payment", row.tenant_id
    created = payment.get("created_at")
    paid_at = datetime.fromtimestamp(int(created), timezone.utc) if isinstance(created, (int, float)) else datetime.now(timezone.utc)
    act = handler(row.purpose)
    settled = await act.settled(session, row)
    row.status, row.razorpay_payment_id, row.paid_at, row.paid_via = DUPLICATE if settled else PAID, payment_id[:64], paid_at, via
    if settled:
        await _tell_duplicate(session, row, payment_id)
        return "duplicate_payment", "already paid: kept for refund", row.tenant_id
    row.tenant_id = await act.apply(session, row, payment_id, paid_at)
    owner = ChargeOrder.link_id == row.link_id if row.link_id else (ChargeOrder.tenant_id == row.tenant_id) & (ChargeOrder.purpose == row.purpose)
    await session.execute(update(ChargeOrder).where(owner, ChargeOrder.status == OPEN, ChargeOrder.id != row.id).values(status=SUPERSEDED))
    await session.flush()
    return "applied", None, row.tenant_id


async def _tell_duplicate(session: AsyncSession, row: ChargeOrder, payment_id: str) -> None:
    from app.subscriptions.autopay import tell_team

    await tell_team(
        session, f"duplicate:{payment_id}", f"A client paid twice: refund ₹{row.amount / 100:,.2f}",
        f"Razorpay payment {payment_id} (order {row.razorpay_order_id}) is for something already paid. Refund it in Razorpay.", row.tenant_id,
    )  # fmt: skip


async def confirm(session: AsyncSession, tenant_id: uuid.UUID, *, order_id: str, payment_id: str, signature: str) -> None:
    """The browser came back from Razorpay: check the signature, then Razorpay's own record. Commits."""
    expected = hmac.new(billing._creds().key_secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature or ""):
        raise ValidationError("The payment could not be verified.", error_code=PaymentErrorCode.INVALID_SIGNATURE)
    payment = await billing._call("GET", f"/payments/{payment_id}")
    outcome, reason, _ = await process(session, order_id, payment, via="confirm", tenant_id=tenant_id)
    await session.commit()
    if outcome == "duplicate_payment":
        raise ConflictError("We already had your payment, so this second one wasn't used. The Ecommee team will refund it.", error_code=BillingErrorCode.DUPLICATE_PAYMENT)  # fmt: skip
    if outcome not in ("applied", "duplicate"):
        raise ValidationError(f"The payment could not be verified: {reason}.", error_code=PaymentErrorCode.VERIFICATION_FAILED)


async def reconcile(session: AsyncSession, now: datetime | None = None, limit: int = 50) -> dict[str, int]:
    """Record captured payments whose webhook never arrived (the scheduler runs this every 10 minutes)."""
    now = now or datetime.now(timezone.utc)
    order_ids = (
        await session.scalars(
            select(ChargeOrder.razorpay_order_id)
            .where(
                ChargeOrder.status.in_((OPEN, SUPERSEDED)), ChargeOrder.created_at > now - WINDOW, ChargeOrder.created_at < now - GRACE,
                (ChargeOrder.last_checked_at.is_(None)) | (ChargeOrder.last_checked_at < now - EVERY),
            )
            .order_by(ChargeOrder.created_at)
            .limit(limit)
        )
    ).all()  # fmt: skip
    counts = {"checked": 0, "applied": 0, "duplicate_payment": 0}
    for order_id in order_ids:
        try:
            payments = await _captured(order_id)
        except ServiceUnavailableError:
            payments = []  # looked at again next round
        try:
            for payment in payments:
                outcome, _, _ = await process(session, order_id, payment, via="reconcile")
                if outcome in counts:
                    counts[outcome] += 1
        except Exception:  # one order that can't be applied must not stop the others
            await session.rollback()
            logger.exception("one-time payment could not be applied", extra={"order": order_id})
        await session.execute(update(ChargeOrder).where(ChargeOrder.razorpay_order_id == order_id).values(last_checked_at=now))
        await session.commit()
        counts["checked"] += 1
    return counts


# ---------------------------------------------------------------- add-ons


async def addons(session: AsyncSession, tenant_id: uuid.UUID) -> dict[str, StoreAddon]:
    rows = await session.scalars(select(StoreAddon).where(StoreAddon.tenant_id == tenant_id, StoreAddon.status == ACTIVE))
    return {a.key: a for a in rows.all()}


async def give(session: AsyncSession, tenant_id: uuid.UUID, key: str, *, detail: str | None = None, price: int = 0, one_time: bool = True) -> StoreAddon:
    """Give a store an add-on, ending the one it replaces (a template level by another)."""
    old = (await addons(session, tenant_id)).get(key)
    if old is not None:
        old.status, old.ended_at = ENDED, datetime.now(timezone.utc)
        await session.flush()
    row = StoreAddon(tenant_id=tenant_id, key=key, detail=detail, price=price, one_time=one_time)
    session.add(row)
    await session.flush()
    return row
