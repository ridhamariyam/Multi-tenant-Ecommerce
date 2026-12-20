"""WhatsApp order requests: save the checkout, then make the order once the store has the money.

- `create`: the storefront's "Send order on WhatsApp". Prices the cart exactly as
  checkout does (server-side, never from the browser), freezes it, gives it a
  WA- number and writes the message. Touches no stock, no sales, no revenue.
- `confirm`: the store checked its bank or UPI app and the money is there. Makes
  one order through the normal order code: the customer by phone (no duplicates),
  stock held atomically (refused if it ran out), payment recorded as checked by
  the store. A request makes at most one order, however often it is confirmed.
"""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import inspect, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.orders.constants import OrderStatus, PaymentMethod, PaymentStatus, TrackingSource
from app.orders.models import Order, OrderTrackingEvent
from app.orders.schemas import CheckoutItem, GuestContact
from app.payments.constants import PaymentProvider, PaymentPurpose
from app.payments.constants import PaymentStatus as CashStatus
from app.payments.models import Payment
from app.whatsapp_orders import models as m
from app.whatsapp_orders.models import WhatsAppOrderRequest, WhatsAppPaymentProof

# A request left unpaid this long is marked expired (the store can still see it).
REQUEST_LIFETIME = timedelta(days=7)
# Columns the request does not freeze: the order gets its own when it is made.
_NOT_FROZEN = {"id", "created_at", "updated_at", "tenant_id", "customer_id", "order_number", "status",
               "payment_status", "payment_method", "idempotency_key"}  # fmt: skip


# ------------------------------------------------------------ JSON freezing


def _pack(value):
    if isinstance(value, Decimal):
        return {"$d": str(value)}
    if isinstance(value, datetime):
        return {"$dt": value.isoformat()}
    if isinstance(value, date):
        return {"$date": value.isoformat()}
    if isinstance(value, uuid.UUID):
        return {"$u": str(value)}
    return value


def _unpack(value):
    if isinstance(value, dict) and len(value) == 1:
        (tag, raw), = value.items()
        if tag == "$d":
            return Decimal(raw)
        if tag == "$dt":
            return datetime.fromisoformat(raw)
        if tag == "$date":
            return date.fromisoformat(raw)
        if tag == "$u":
            return uuid.UUID(raw)
    return value


def freeze_order(order: Order) -> dict:
    return {
        attr.key: _pack(getattr(order, attr.key))
        for attr in inspect(Order).column_attrs
        if attr.key not in _NOT_FROZEN
    }


def freeze_items(items: list[CheckoutItem]) -> list[dict]:
    return [{name: _pack(getattr(item, name)) for name in CheckoutItem.model_fields} for item in items]


def thaw(data: dict) -> dict:
    return {key: _unpack(value) for key, value in data.items()}


def money(amount: Decimal | None) -> str:
    return f"₹{(amount or Decimal('0')):,.2f}"


# ------------------------------------------------------------------ message


def message_text(req: WhatsAppOrderRequest, store_name: str) -> str:
    lines = [f"Hi {store_name}, I'd like to place this order.", f"Order request: {req.request_number}", ""]
    for i, item in enumerate(req.items, start=1):
        name = item["product_name"]
        option = item.get("variant_name")
        qty = item["quantity"]
        unit = _unpack(item["unit_price"])
        lines.append(f"{i}. {name}")
        if option and option != name:
            lines.append(f"   {option if ':' in option else 'Size: ' + option}")
        lines.append(f"   Quantity: {qty} × {money(unit)} = {money(_unpack(item['subtotal']))}")
    lines += ["", f"Items: {money(req.subtotal)}"]
    if req.discount_amount:
        lines.append(f"Discount{f' ({req.coupon_code})' if req.coupon_code else ''}: −{money(req.discount_amount)}")
    lines.append(f"Delivery: {money(req.shipping_amount) if req.shipping_amount else 'Free'}")
    if req.tax_amount:
        lines.append(f"GST: {money(req.tax_amount)}")
    lines += [f"Total to pay: {money(req.total_amount)}", ""]
    a = req.address
    place = ", ".join(p for p in [a.get("address_line_1"), a.get("address_line_2"), a.get("city"), a.get("state"), a.get("postal_code")] if p)
    lines += [f"Name: {req.customer_name}", f"Phone: {req.customer_phone}"]
    if req.customer_email:
        lines.append(f"Email: {req.customer_email}")
    lines += [f"Deliver to: {a.get('full_name')}, {a.get('phone')}, {place}", "",
              "Please send me the payment details. I'll share the payment screenshot here."]  # fmt: skip
    return "\n".join(lines)


# ------------------------------------------------------------------ service


class WhatsAppOrderService:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID) -> None:
        self.session = session
        self.tenant_id = tenant_id

    # ---- storefront

    async def create(self, *, cart, contact: GuestContact, address, client_key: str, store_name: str) -> WhatsAppOrderRequest:
        from app.orders.service import CheckoutService, Destination

        existing = await self.session.scalar(
            select(WhatsAppOrderRequest).where(WhatsAppOrderRequest.tenant_id == self.tenant_id, WhatsAppOrderRequest.client_key == client_key)
        )
        if existing is not None:
            return existing  # a second click on the same checkout

        checkout = CheckoutService(self.session, self.tenant_id, None)
        destination = Destination.of(address)
        quote = await checkout._quote(
            cart, destination=destination, coupon_code=None, payment_method=PaymentMethod.WHATSAPP,
            phones=sorted({contact.phone, destination.phone}), for_update=False,
        )  # fmt: skip
        checkout._require_orderable(quote, destination)
        frozen = checkout.build_order(
            quote, destination, order_number="", payment_method=PaymentMethod.WHATSAPP,
            contact_email=str(contact.email).lower() if contact.email else None, is_guest=True, idempotency_key=None,
        )  # fmt: skip
        summary = quote.preview
        items = freeze_items(summary.items)

        # The same cart, details and total already waiting: the shopper clicked again on a fresh page.
        same = await self.session.scalar(
            select(WhatsAppOrderRequest).where(
                WhatsAppOrderRequest.tenant_id == self.tenant_id, WhatsAppOrderRequest.status == m.PENDING,
                WhatsAppOrderRequest.cart_id == cart.id, WhatsAppOrderRequest.customer_phone == contact.phone,
                WhatsAppOrderRequest.total_amount == summary.total_amount,
                WhatsAppOrderRequest.created_at > datetime.now(timezone.utc) - timedelta(hours=1),
            ).order_by(WhatsAppOrderRequest.created_at.desc()).limit(1)
        )  # fmt: skip
        if same is not None and same.items == items:
            return same

        number = await self.session.scalar(select(m.REQUEST_NUMBER_SEQUENCE.next_value()))
        req = WhatsAppOrderRequest(
            tenant_id=self.tenant_id, request_number=f"{m.REQUEST_PREFIX}{number}", status=m.PENDING,
            client_key=client_key, cart_id=cart.id, customer_name=contact.name, customer_phone=contact.phone,
            customer_email=str(contact.email).lower() if contact.email else None, marketing_opt_in=contact.marketing_opt_in,
            address=address.model_dump(mode="json", exclude={"is_default"}), items=items, order_snapshot=freeze_order(frozen),
            coupon_code=summary.coupon_code, subtotal=summary.subtotal, discount_amount=summary.discount_amount,
            shipping_amount=summary.shipping_amount, tax_amount=summary.tax_amount, total_amount=summary.total_amount,
            message="", expires_at=datetime.now(timezone.utc) + REQUEST_LIFETIME,
        )  # fmt: skip
        req.message = message_text(req, store_name)
        self.session.add(req)
        try:
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            again = await self.session.scalar(
                select(WhatsAppOrderRequest).where(WhatsAppOrderRequest.tenant_id == self.tenant_id, WhatsAppOrderRequest.client_key == client_key)
            )
            if again is None:
                raise
            return again
        await self.session.refresh(req)
        return req

    # ---- dashboard

    async def expire_old(self) -> None:
        await self.session.execute(
            update(WhatsAppOrderRequest)
            .where(WhatsAppOrderRequest.tenant_id == self.tenant_id, WhatsAppOrderRequest.status == m.PENDING,
                   WhatsAppOrderRequest.expires_at < datetime.now(timezone.utc))
            .values(status=m.EXPIRED)
        )  # fmt: skip
        await self.session.commit()

    async def list(self, *, status: str | None, q: str | None, limit: int = 200) -> list[WhatsAppOrderRequest]:
        await self.expire_old()
        query = select(WhatsAppOrderRequest).where(WhatsAppOrderRequest.tenant_id == self.tenant_id)
        if status:
            query = query.where(WhatsAppOrderRequest.status == status)
        if q and q.strip():
            text = q.strip()
            digits = re.sub(r"\D", "", text)
            like = f"%{text}%"
            conditions = [WhatsAppOrderRequest.request_number.ilike(like), WhatsAppOrderRequest.customer_name.ilike(like)]
            if digits:
                conditions += [WhatsAppOrderRequest.request_number.ilike(f"%{digits}%"), WhatsAppOrderRequest.customer_phone.ilike(f"%{digits[-10:]}%")]
            query = query.where(or_(*conditions))
        return list((await self.session.scalars(query.order_by(WhatsAppOrderRequest.created_at.desc()).limit(limit))).all())

    async def get(self, ref: str, *, lock: bool = False) -> WhatsAppOrderRequest:
        """By id, or by its number typed any way: "WA-100028", "wa100028" or "100028"."""
        query = select(WhatsAppOrderRequest).where(WhatsAppOrderRequest.tenant_id == self.tenant_id)
        try:
            query = query.where(WhatsAppOrderRequest.id == uuid.UUID(ref))
        except ValueError:
            digits = re.sub(r"\D", "", ref)
            if not digits:
                raise NotFoundError("No WhatsApp order request with that ID") from None
            query = query.where(WhatsAppOrderRequest.request_number == f"{m.REQUEST_PREFIX}{digits}")
        if lock:
            query = query.with_for_update()
        req = await self.session.scalar(query)
        if req is None:
            raise NotFoundError("No WhatsApp order request with that ID")
        if req.status == m.PENDING and req.expires_at < datetime.now(timezone.utc):
            req.status = m.EXPIRED
            await self.session.flush()
        return req

    async def proof(self, req: WhatsAppOrderRequest) -> WhatsAppPaymentProof | None:
        return await self.session.scalar(
            select(WhatsAppPaymentProof).where(WhatsAppPaymentProof.tenant_id == self.tenant_id, WhatsAppPaymentProof.request_id == req.id)
        )

    async def save_proof(self, ref: str, content_type: str, data: bytes, user_id: uuid.UUID) -> WhatsAppOrderRequest:
        from app.catalogue.uploads import check_image

        req = await self.get(ref, lock=True)
        if req.status in (m.CANCELLED,):
            raise ConflictError("This request was cancelled.")
        image = check_image(content_type, data)
        existing = await self.proof(req)
        if existing is not None:
            existing.content_type, existing.size, existing.data, existing.uploaded_by = image.content_type, len(data), data, user_id
        else:
            self.session.add(WhatsAppPaymentProof(tenant_id=self.tenant_id, request_id=req.id, content_type=image.content_type,
                                                  size=len(data), data=data, uploaded_by=user_id))  # fmt: skip
        await self.session.commit()
        return req

    async def cancel(self, ref: str, reason: str | None) -> WhatsAppOrderRequest:
        req = await self.get(ref, lock=True)
        if req.status == m.CONFIRMED:
            raise ConflictError("This request is already an order. Cancel the order instead.")
        if req.status == m.CANCELLED:
            return req
        req.status, req.cancelled_at = m.CANCELLED, datetime.now(timezone.utc)
        req.cancel_reason = (reason or "").strip()[:300] or None
        await self.session.commit()
        return req

    async def confirm(self, ref: str, *, user, transaction_reference: str, received_amount: Decimal, payment_verified: bool) -> WhatsAppOrderRequest:
        """Make the order. Safe to call twice: the second call returns the same request and order."""
        from app.coupons.service import CouponService
        from app.orders.service import CheckoutService
        from app.subscriptions import order_limit

        if not payment_verified:
            raise ValidationError(
                "Check your bank or UPI app first: confirm only when the money has arrived. A screenshot alone is not proof.",
                details=[{"field": "payment_verified", "message": "Required"}],
            )
        reference = (transaction_reference or "").strip()
        if len(reference) < 4:
            raise ValidationError("Enter the transaction reference (UTR or UPI reference) from your bank or UPI app.",
                                  details=[{"field": "transaction_reference", "message": "Required"}])  # fmt: skip
        req = await self.get(ref, lock=True)
        if req.status == m.CONFIRMED:
            return req
        if req.status == m.CANCELLED:
            raise ConflictError("This request was cancelled.")
        if req.status == m.EXPIRED:
            raise ConflictError("This request has expired. Ask the customer to send the order again from the store.")
        if received_amount < req.total_amount:
            raise ValidationError(
                f"The amount received ({money(received_amount)}) is less than the total to pay ({money(req.total_amount)}).",
                details=[{"field": "received_amount", "message": "Less than the total"}],
            )

        checkout = CheckoutService(self.session, self.tenant_id, None)
        try:
            customer = await checkout._guest_customer(
                GuestContact(name=req.customer_name, phone=req.customer_phone, email=req.customer_email, marketing_opt_in=req.marketing_opt_in)
            )
            if req.marketing_opt_in and req.customer_email:
                from app.marketing.service import set_consent

                await set_consent(self.session, customer, True, req.customer_email)
            order_number = await checkout._next_order_number()
            items = [CheckoutItem(**thaw(item)) for item in req.items]
            for item in items:
                # Atomic: refused if another order took the last ones since the request was sent.
                await checkout.inventory.reserve(item.variant_id, item.quantity, reference=order_number, commit=False)
            now = datetime.now(timezone.utc)
            order = Order(
                **thaw(req.order_snapshot), tenant_id=self.tenant_id, customer_id=customer.id, order_number=order_number,
                status=OrderStatus.CONFIRMED.value, payment_status=PaymentStatus.PAID.value,
                payment_method=PaymentMethod.WHATSAPP.value, idempotency_key=f"whatsapp:{req.id}",
            )  # fmt: skip
            self.session.add(order)
            await self.session.flush()
            await order_limit.after_order_placed(self.session, self.tenant_id)
            for row in checkout.build_items(order.id, items):
                self.session.add(row)
            if order.coupon_id is not None:
                coupons = CouponService(self.session, self.tenant_id)
                coupon = await coupons.lock(order.coupon_id)
                if coupon is not None:
                    await coupons.record_redemption(coupon, customer.id, order.id, order.discount_amount)
            self.session.add(Payment(
                tenant_id=self.tenant_id, order_id=order.id, amount=order.total_amount, status=CashStatus.PAID.value,
                provider=PaymentProvider.PREPAID.value, purpose=PaymentPurpose.FULL.value, remitted_at=now,
                remittance_reference=reference[:100],
            ))  # fmt: skip
            for status, text in ((OrderStatus.PENDING, f"Order placed on WhatsApp ({req.request_number})"),
                                 (OrderStatus.CONFIRMED, f"Payment received and checked by the store (ref {reference[:60]})")):
                self.session.add(OrderTrackingEvent(tenant_id=self.tenant_id, order_id=order.id, status=status.value,
                                                    description=text, source=TrackingSource.ADMIN.value, occurred_at=now))  # fmt: skip
            req.status, req.order_id, req.confirmed_at, req.confirmed_by = m.CONFIRMED, order.id, now, user.id
            req.transaction_reference, req.received_amount, req.payment_verified = reference[:100], received_amount, True
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            again = await self.get(ref)
            if again.status == m.CONFIRMED:
                return again
            raise ConflictError("Could not make the order, please try again.") from exc
        except Exception:
            await self.session.rollback()
            raise
        await self.session.refresh(req)
        return req
