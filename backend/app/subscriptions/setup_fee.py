"""The sign-up payment: the one-time setup fee and the first month, together.

From 19 Dec 2026 sign-up takes both in one Razorpay order on the platform's own
account (Basic ₹500 + ₹699 = ₹1,199; Pro ₹1,500 + ₹1,499 = ₹2,999, plus the
platform's plan tax, 0% by default). It is recorded as one plan payment with
the setup fee and the subscription kept apart (setup_fee_amount and
subscription_amount). The month is prepaid: the store stays in setup while the
team builds it, and the month starts when it goes live (payments.start_prepaid_plan).

Orders made before this change (purpose "setup_fee", the setup fee alone) are
still honoured when they are paid: they record the setup fee only.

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

PURPOSE = "signup"  # setup fee + first month
LEGACY_PURPOSE = "setup_fee"  # the setup fee alone (orders made before 19 Dec 2026)
PURPOSES = (PURPOSE, LEGACY_PURPOSE)
SIGN_UP_PLANS = ("BASIC", "PRO")
SIGN_UP_PERIOD = "monthly"


async def _unpaid_subscription(session: AsyncSession, tenant_id: uuid.UUID) -> BrandSubscription | None:
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id))
    if sub is not None and sub.setup_fee_paid_at is not None:
        raise ConflictError("Your setup fee is already paid.")
    return sub


async def start_checkout(session: AsyncSession, tenant: Tenant, plan_code: str, billing_period: str = SIGN_UP_PERIOD) -> dict[str, Any]:
    """Setup fee + the first period (a month, or a year for yearly billing)."""
    if plan_code not in SIGN_UP_PLANS:
        raise ValidationError("Choose Basic or Pro.")
    if billing_period not in ("monthly", "yearly"):
        raise ValidationError("Choose monthly or yearly billing.")
    await _unpaid_subscription(session, tenant.id)
    plan = await plan_by_code(session, plan_code)
    first = plan.yearly_price if billing_period == "yearly" else plan.monthly_price
    if not plan.is_active or not plan.is_public or plan.setup_fee <= 0 or first <= 0:
        raise ValidationError("Choose one of the listed plans.")
    _, amount = await with_plan_tax(session, plan.setup_fee + first)
    created = await billing._call(
        "POST",
        "/orders",
        {
            "amount": amount,
            "currency": "INR",
            "receipt": f"signup-{uuid.uuid4().hex[:20]}",
            # Our own record of the split, read back from Razorpay's copy of the order when it is paid.
            "notes": {
                "purpose": PURPOSE, "tenant_id": str(tenant.id), "plan_code": plan.code,
                "billing_period": billing_period, "setup_fee": str(plan.setup_fee), "subscription": str(first),
            },
        },
    )  # fmt: skip
    return {
        "order_id": str(created["id"]),
        "key_id": billing._creds().key_id,
        "amount": amount,
        "currency": "INR",
        "plan_code": plan.code,
        "billing_period": billing_period,
        "setup_fee": plan.setup_fee,
        "first_month": first,  # the first period's price (a year's, for yearly)
        "label": f"{plan.name}: one-time setup + first {'year' if billing_period == 'yearly' else 'month'}",
    }


def _signature_ok(order_id: str, payment_id: str, signature: str) -> bool:
    expected = hmac.new(billing._creds().key_secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def _problem(order: dict[str, Any], payment: dict[str, Any], tenant_id: uuid.UUID) -> str | None:
    """Why this payment cannot pay this brand's setup fee (None when it can)."""
    notes = order.get("notes") if isinstance(order.get("notes"), dict) else {}
    if notes.get("purpose") not in PURPOSES:
        return "order is not for a sign-up payment"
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


async def _record(session: AsyncSession, tenant_id: uuid.UUID, payment: dict[str, Any], order: dict[str, Any]) -> None:
    """Record a verified payment. `order` is Razorpay's copy of our order: its notes say what was bought."""
    from app.subscriptions.payments import record_charge, record_payment

    created = payment.get("created_at")
    paid_at = datetime.fromtimestamp(int(created), timezone.utc) if isinstance(created, (int, float)) else datetime.now(timezone.utc)
    notes = order.get("notes") if isinstance(order.get("notes"), dict) else {}
    if notes.get("purpose") == PURPOSE:
        await record_payment(
            session, tenant_id, plan_code=str(notes.get("plan_code")), billing_period=str(notes.get("billing_period") or SIGN_UP_PERIOD),
            amount=int(payment["amount"]), paid_at=paid_at, reference=str(payment["id"]), provider="razorpay",
            note="Paid online at sign-up: setup fee and first month", setup_fee_amount=int(notes.get("setup_fee") or 0),
            prepaid=True,
        )  # fmt: skip
    else:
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
    await _record(session, tenant_id, payment, order)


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
    await _record(session, tenant_id, entity, order)
    return "applied", None, tenant_id
