"""Prepaid message / AI-image packs, bought with a one-time Razorpay payment.

Paid on the platform's own Razorpay account (never the brand's). A pack is
credited only after the payment is proven: the checkout signature
(order_id|payment_id, HMAC with the platform key secret) and Razorpay's own
record of the payment (same order, the exact amount, INR, captured). The
billing webhook credits the same way, so whichever arrives first wins and
the other is a no-op: one pack per payment id (unique payment_ref).
"""

from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import flags
from app.core.error_codes import BillingErrorCode, PaymentErrorCode
from app.core.exceptions import NotFoundError, PermissionDeniedError, ValidationError
from app.subscriptions import billing
from app.subscriptions.constants import PACKS
from app.subscriptions.entitlements import get_entitlements
from app.subscriptions.models import CreditPack, PackOrder
from app.tenants.models import Tenant

PURPOSE = "credit_pack"


def _pack(code: str) -> dict:
    pack = PACKS.get(code)
    if pack is None:
        raise NotFoundError("Unknown pack", error_code=BillingErrorCode.PACK_NOT_FOUND)
    if pack["kind"] in flags.disabled_pack_kinds():
        flags.require_enabled(flags.PlatformFlag.AI_STUDIO)
    return pack


async def start_checkout(session: AsyncSession, tenant: Tenant, code: str) -> dict[str, Any]:
    pack = _pack(code)
    await billing.require_checkout_open(session, tenant.id)
    ent = await get_entitlements(session, tenant.id)
    if ent.trialing:
        raise PermissionDeniedError(
            "Packs can be bought once your first month is paid: until then there are no messages or AI images.",
            error_code=BillingErrorCode.QUOTA_EXHAUSTED,
        )
    created = await billing._call(
        "POST",
        "/orders",
        {
            "amount": pack["price"],
            "currency": "INR",
            "receipt": f"pack-{uuid.uuid4().hex[:20]}",
            "notes": {"purpose": PURPOSE, "tenant_id": str(tenant.id), "pack_code": code},
        },
    )
    order = PackOrder(tenant_id=tenant.id, pack_code=code, amount=pack["price"], currency="INR", razorpay_order_id=str(created["id"]))
    session.add(order)
    await session.commit()
    return {
        "order_id": order.razorpay_order_id,
        "key_id": billing._creds().key_id,
        "amount": order.amount,
        "currency": order.currency,
        "pack_code": code,
        "label": pack["label"],
    }


def _signature_ok(order_id: str, payment_id: str, signature: str) -> bool:
    expected = hmac.new(billing._creds().key_secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def _matches(order: PackOrder, payment: dict[str, Any]) -> str | None:
    """Why this payment cannot pay for this order (None when it can)."""
    if str(payment.get("order_id")) != order.razorpay_order_id:
        return "payment is for another order"
    if int(payment.get("amount") or -1) != order.amount:
        return "amount does not match the pack price"
    if str(payment.get("currency") or "").upper() != order.currency:
        return "currency does not match"
    if str(payment.get("status")) != "captured":
        return "payment is not captured yet"
    return None


async def _credit(session: AsyncSession, order: PackOrder, payment_id: str) -> bool:
    """Add the pack once per payment. Returns whether this call added it."""
    pack = _pack(order.pack_code)
    now = datetime.now(timezone.utc)
    result = await session.execute(
        insert(CreditPack)
        .values(
            id=uuid.uuid4(), tenant_id=order.tenant_id, kind=pack["kind"], pack_code=order.pack_code,
            credits_total=pack["credits"], credits_used=0, amount=order.amount, purchased_at=now, payment_ref=payment_id,
        )
        .on_conflict_do_nothing(constraint="uq_credit_packs_payment_ref")
    )  # fmt: skip
    added = bool(result.rowcount)
    if order.status != "PAID":
        order.status, order.razorpay_payment_id, order.paid_at = "PAID", payment_id, now
    if added:
        from app.notifications.platform_emails import pack_receipt

        await pack_receipt(session, order, pack, payment_id)
    await session.commit()
    return added


async def confirm_checkout(session: AsyncSession, tenant_id: uuid.UUID, *, order_id: str, payment_id: str, signature: str) -> bool:
    if not _signature_ok(order_id, payment_id, signature):
        raise ValidationError("The payment could not be verified.", error_code=PaymentErrorCode.INVALID_SIGNATURE)
    order = await session.scalar(
        select(PackOrder).where(PackOrder.tenant_id == tenant_id, PackOrder.razorpay_order_id == order_id).with_for_update()
    )
    if order is None:
        raise NotFoundError("Pack order not found", error_code=BillingErrorCode.PACK_NOT_FOUND)
    payment = await billing._call("GET", f"/payments/{payment_id}")
    problem = _matches(order, payment)
    if problem:
        raise ValidationError(f"The payment could not be verified: {problem}.", error_code=PaymentErrorCode.VERIFICATION_FAILED)
    return await _credit(session, order, payment_id)


async def apply_webhook_payment(session: AsyncSession, entity: dict[str, Any]) -> tuple[str, str | None, uuid.UUID | None]:
    """A captured payment event for a pack: (outcome, reason, tenant). Does not commit on rejection."""
    order = await session.scalar(
        select(PackOrder).where(PackOrder.razorpay_order_id == str(entity.get("order_id") or "")).with_for_update()
    )
    if order is None:
        return "ignored", "no pack order for this payment", None
    noted = (entity.get("notes") or {}).get("tenant_id") if isinstance(entity.get("notes"), dict) else None
    if noted is not None and str(noted) != str(order.tenant_id):
        return "rejected", "payment notes name another brand", order.tenant_id
    problem = _matches(order, entity)
    if problem:
        return "rejected", problem, order.tenant_id
    added = await _credit(session, order, str(entity.get("id")))
    return ("applied" if added else "duplicate"), None, order.tenant_id
