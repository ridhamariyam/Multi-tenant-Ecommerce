"""The one-time setup fee, paid on its own when a client signs up (user, 2026-12-19).

Sign-up asks only for the setup fee: the team builds the store, and the first
month (monthly or yearly) is paid after the client reviews it. The payment is a
one-time Razorpay order on the platform's own account, like a prepaid pack.

It is recorded only once proven: the checkout signature (order_id|payment_id,
HMAC with the platform key secret), and Razorpay's own records of the order (ours:
purpose, brand, amount) and of the payment (that order, the exact amount, INR,
captured). The billing webhook records it the same way, so whichever arrives
first wins; the payment id is the reference, so a second record is a no-op.
Once recorded the store is "in setup" (billed by hand, setup fee paid).
"""

from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.error_codes import PaymentErrorCode
from app.core.exceptions import ConflictError, ValidationError
from app.subscriptions import billing
from app.subscriptions.models import BrandSubscription, PaymentKind
from app.subscriptions.service import plan_by_code, with_plan_tax
from app.tenants.models import Tenant

PURPOSE = "setup_fee"
SIGN_UP_PLANS = ("BASIC", "PRO")


async def _unpaid_subscription(session: AsyncSession, tenant_id: uuid.UUID) -> BrandSubscription | None:
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id))
    if sub is not None and sub.setup_fee_paid_at is not None:
        raise ConflictError("Your setup fee is already paid.")
    return sub


async def start_checkout(session: AsyncSession, tenant: Tenant, plan_code: str) -> dict[str, Any]:
    if plan_code not in SIGN_UP_PLANS:
        raise ValidationError("Choose Basic or Pro.")
    await _unpaid_subscription(session, tenant.id)
    plan = await plan_by_code(session, plan_code)
    if not plan.is_active or not plan.is_public or plan.setup_fee <= 0:
        raise ValidationError("Choose one of the listed plans.")
    _, amount = await with_plan_tax(session, plan.setup_fee)
    created = await billing._call(
        "POST",
        "/orders",
        {
            "amount": amount,
            "currency": "INR",
            "receipt": f"setup-{uuid.uuid4().hex[:20]}",
            "notes": {"purpose": PURPOSE, "tenant_id": str(tenant.id), "plan_code": plan.code},
        },
    )
    return {
        "order_id": str(created["id"]),
        "key_id": billing._creds().key_id,
        "amount": amount,
        "currency": "INR",
        "plan_code": plan.code,
        "label": f"{plan.name} — one-time setup",
    }


def _signature_ok(order_id: str, payment_id: str, signature: str) -> bool:
    expected = hmac.new(billing._creds().key_secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def _problem(order: dict[str, Any], payment: dict[str, Any], tenant_id: uuid.UUID) -> str | None:
    """Why this payment cannot pay this brand's setup fee (None when it can)."""
    notes = order.get("notes") if isinstance(order.get("notes"), dict) else {}
    if notes.get("purpose") != PURPOSE:
        return "order is not for a setup fee"
    if str(notes.get("tenant_id")) != str(tenant_id):
        return "order is for another brand"
    if str(payment.get("order_id")) != str(order.get("id")):
        return "payment is for another order"
    if int(payment.get("amount") or -1) != int(order.get("amount") or -2):
        return "amount does not match the order"
    if str(payment.get("currency") or "").upper() != "INR":
        return "currency does not match"
    if str(payment.get("status")) != "captured":
        return "payment is not captured yet"
    return None


async def _record(session: AsyncSession, tenant_id: uuid.UUID, payment: dict[str, Any]) -> None:
    from app.subscriptions.payments import record_charge

    created = payment.get("created_at")
    paid_at = datetime.fromtimestamp(int(created), timezone.utc) if isinstance(created, (int, float)) else datetime.now(timezone.utc)
    await record_charge(
        session, tenant_id, kind=PaymentKind.SETUP_FEE, amount=int(payment["amount"]), paid_at=paid_at,
        reference=str(payment["id"]), provider="razorpay", note="Paid online at sign-up",
    )  # fmt: skip
    await session.commit()


async def confirm_checkout(session: AsyncSession, tenant_id: uuid.UUID, *, order_id: str, payment_id: str, signature: str) -> None:
    if not _signature_ok(order_id, payment_id, signature):
        raise ValidationError("The payment could not be verified.", error_code=PaymentErrorCode.INVALID_SIGNATURE)
    order = await billing._call("GET", f"/orders/{order_id}")
    payment = await billing._call("GET", f"/payments/{payment_id}")
    problem = _problem(order, payment, tenant_id)
    if problem:
        raise ValidationError(f"The payment could not be verified: {problem}.", error_code=PaymentErrorCode.VERIFICATION_FAILED)
    await _record(session, tenant_id, payment)


async def apply_webhook_payment(session: AsyncSession, entity: dict[str, Any]) -> tuple[str, str | None, uuid.UUID | None]:
    """A captured setup-fee payment event: (outcome, reason, tenant)."""
    notes = entity.get("notes") if isinstance(entity.get("notes"), dict) else {}
    try:
        tenant_id = uuid.UUID(str(notes.get("tenant_id")))
    except ValueError:
        return "rejected", "payment notes name no brand", None
    if not entity.get("order_id") or not entity.get("id"):
        return "rejected", "payment has no order", tenant_id
    order = await billing._call("GET", f"/orders/{entity['order_id']}")
    problem = _problem(order, entity, tenant_id)
    if problem:
        return "rejected", problem, tenant_id
    from app.subscriptions.models import PlanPayment

    seen = await session.scalar(
        select(PlanPayment.id).where(PlanPayment.provider == "razorpay", PlanPayment.reference == str(entity["id"]))
    )
    if seen is not None:
        return "duplicate", None, tenant_id
    await _record(session, tenant_id, entity)
    return "applied", None, tenant_id
