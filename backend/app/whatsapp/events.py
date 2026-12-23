"""Finds what a store should message about: orders, unconfirmed cash orders, carts left behind.

Runs from the scheduler and only reads what checkout and the dashboard already saved, so
placing an order never waits for, or fails because of, WhatsApp.
"""

from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cart.models import Cart, CartItem, CartStatus
from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.integrations.order_sheets import is_sale
from app.orders.constants import OrderStatus, PaymentMethod
from app.orders.models import Order, OrderTrackingEvent
from app.stores.models import Store
from app.stores.service import store_url
from app.tenants.models import Tenant
from app.whatsapp import models as m
from app.whatsapp import service
from app.whatsapp import templates as t

WAITING, CONFIRMED, NOT_CONFIRMED = "WAITING", "CONFIRMED", "NOT_CONFIRMED"
RECENT = timedelta(hours=24)  # nothing older is ever messaged
COD_WAIT = timedelta(hours=24)
CART_AFTER, CART_UNTIL = timedelta(hours=1), timedelta(hours=48)
# Before the parcel leaves: afterwards a confirmation means nothing.
OPEN = (OrderStatus.PENDING.value, OrderStatus.CONFIRMED.value, OrderStatus.PROCESSING.value, OrderStatus.PACKED.value)


def rupees(amount, currency: str = "INR") -> str:
    text = f"{amount:,.2f}".removesuffix(".00")
    return f"₹{text}" if currency == "INR" else f"{currency} {text}"


async def _brand(session: AsyncSession, tenant_id: uuid.UUID) -> tuple[Tenant, Store | None, str]:
    tenant = await session.get(Tenant, tenant_id)
    store = await session.scalar(select(Store).where(Store.tenant_id == tenant_id))
    return tenant, store, (store.name if store else None) or tenant.name


def _first(name: str | None) -> str:
    return (name or "").strip().split(" ")[0] or "there"


async def queue_all(session: AsyncSession, now: datetime | None = None) -> dict[str, int]:
    """One pass over every store with something switched on. Commits per store."""
    now = now or datetime.now(timezone.utc)
    out = {"queued": 0, "not_confirmed": 0, "failed": 0}
    if not service.on():
        return out
    s = m.WhatsAppSettings
    ids = (await session.scalars(select(s.tenant_id).where(s.order_updates | s.cod_confirmation | s.cart_reminders))).all()
    for tenant_id in ids:
        try:
            if await service.allowed(session, tenant_id):
                out["queued"] += await _orders(session, tenant_id, now) + await _carts(session, tenant_id, now)
            out["not_confirmed"] += await _expire_cod(session, tenant_id, now)
            await session.commit()
        except Exception:  # noqa: BLE001 - one store must not stop the others
            await session.rollback()
            service.log.exception("whatsapp events failed", extra={"tenant_id": str(tenant_id)})
            out["failed"] += 1
    return out


async def _orders(session: AsyncSession, tenant_id: uuid.UUID, now: datetime) -> int:
    row = await service.settings_row(session, tenant_id)
    if not (row.order_updates or row.cod_confirmation):
        return 0
    tenant, store, brand = await _brand(session, tenant_id)
    queued, site = 0, store_url(store) if store else None
    is_cod = Order.payment_method == PaymentMethod.CASH_ON_DELIVERY.value

    def unsent(kind: str):
        return ~exists().where(m.WhatsAppMessage.dedupe_key == func.concat(f"{kind}:", Order.id))

    def track(order: Order) -> str | None:
        return f"{site}/track-order?order={order.order_number}" if site else None

    if row.cod_confirmation and site:
        since = max(row.cod_confirmation_since or now, now - RECENT)
        orders = await session.scalars(
            select(Order).where(Order.tenant_id == tenant_id, is_sale(), is_cod, Order.cod_confirmation.is_(None), Order.status.in_(OPEN),
                                Order.created_at >= since, unsent(t.COD_CONFIRM)).limit(200)
        )  # fmt: skip
        for order in orders.all():
            if await service.enqueue(
                session, tenant_id, template=t.COD_CONFIRM, kind=m.ORDER, to=order.delivery_phone, key=f"{t.COD_CONFIRM}:{order.id}", now=now,
                params=[_first(order.delivery_name), order.order_number, brand, rupees(order.total_amount, tenant.currency)],
                link=f"{site}/confirm-order?t={cod_token(order.id)}", order_id=order.id,
            ):  # fmt: skip
                order.cod_confirmation, order.cod_confirmation_at = WAITING, now
                queued += 1
    if not row.order_updates:
        return queued
    since = max(row.order_updates_since or now, now - RECENT)
    fresh = select(Order).where(Order.tenant_id == tenant_id, is_sale(), Order.created_at >= since, unsent(t.ORDER_CONFIRMED))
    if row.cod_confirmation:  # a cash order gets the "please confirm" message instead of a second one
        fresh = fresh.where(~is_cod)
    for order in (await session.scalars(fresh.limit(200))).all():
        queued += await service.enqueue(
            session, tenant_id, template=t.ORDER_CONFIRMED, kind=m.ORDER, to=order.delivery_phone, key=f"{t.ORDER_CONFIRMED}:{order.id}", now=now,
            params=[_first(order.delivery_name), order.order_number, brand, rupees(order.total_amount, tenant.currency)], link=track(order), order_id=order.id,
        )  # fmt: skip
    for template, statuses in (
        (t.ORDER_SHIPPED, (OrderStatus.SHIPPED.value, OrderStatus.OUT_FOR_DELIVERY.value)), (t.ORDER_DELIVERED, (OrderStatus.DELIVERED.value,)),
    ):  # fmt: skip
        moved = exists().where(
            OrderTrackingEvent.tenant_id == tenant_id, OrderTrackingEvent.order_id == Order.id,
            OrderTrackingEvent.status.in_(statuses), OrderTrackingEvent.occurred_at >= since,
        )  # fmt: skip
        found = await session.scalars(select(Order).where(Order.tenant_id == tenant_id, Order.status.in_(statuses), moved, unsent(template)).limit(200))
        for order in found.all():
            params = [_first(order.delivery_name), order.order_number, brand]
            if template == t.ORDER_SHIPPED:
                parts = [f"Courier: {order.courier_name}" if order.courier_name else "", f"tracking number {order.tracking_number}" if order.tracking_number else ""]
                said = ", ".join(p for p in parts if p)
                params.append(f"{said[0].upper()}{said[1:]}." if said else "It's on the way.")
            queued += await service.enqueue(
                session, tenant_id, template=template, kind=m.ORDER, to=order.delivery_phone, key=f"{template}:{order.id}", now=now,
                params=params, link=track(order), order_id=order.id,
            )  # fmt: skip
    return queued


# ------------------------------------------------- cash on delivery


def cod_token(order_id: uuid.UUID) -> str:
    sign = hmac.new(get_settings().jwt_secret.encode(), f"cod-confirm:{order_id}".encode(), hashlib.sha256).hexdigest()[:32]
    return f"{order_id.hex}.{sign}"


async def _by_token(session: AsyncSession, tenant_id: uuid.UUID, token: str, *, lock: bool = False) -> Order:
    try:
        order_id = uuid.UUID(hex=token.split(".")[0])
    except ValueError as exc:
        raise NotFoundError("This link is not valid.") from exc
    if not hmac.compare_digest(cod_token(order_id), token):
        raise NotFoundError("This link is not valid.")
    query = select(Order).where(Order.tenant_id == tenant_id, Order.id == order_id)
    order = await session.scalar(query.with_for_update() if lock else query)
    if order is None:
        raise NotFoundError("This link is not valid.")
    return order


def _cod_state(order: Order) -> str:
    if order.cod_confirmation == CONFIRMED:
        return "confirmed"
    if order.status == OrderStatus.CANCELLED.value:
        return "cancelled"
    return "open" if order.status in OPEN else "sent"


async def cod_view(session: AsyncSession, tenant: Tenant, token: str) -> dict:
    """What the confirm page shows. No address or phone: the link may be forwarded."""
    order = await _by_token(session, tenant.id, token)
    return {"order_number": order.order_number, "total": rupees(order.total_amount, tenant.currency), "state": _cod_state(order)}


async def cod_confirm(session: AsyncSession, tenant: Tenant, token: str) -> dict:
    """The shopper pressed Confirm. Also accepted late, as long as the parcel hasn't left. Commits."""
    order = await _by_token(session, tenant.id, token, lock=True)
    state = _cod_state(order)
    if state == "cancelled":
        raise ConflictError("This order was cancelled.")
    if state == "open":
        order.cod_confirmation, order.cod_confirmation_at = CONFIRMED, datetime.now(timezone.utc)
    await session.commit()
    return await cod_view(session, tenant, token)


async def mark_confirmed(session: AsyncSession, tenant_id: uuid.UUID, order_id: uuid.UUID) -> dict:
    """The owner checked with the shopper themselves. Commits."""
    order = await session.scalar(select(Order).where(Order.tenant_id == tenant_id, Order.id == order_id).with_for_update())
    if order is None:
        raise NotFoundError("Order not found")
    if order.cod_confirmation is None:
        raise ConflictError("The shopper was not asked to confirm this order.")
    order.cod_confirmation, order.cod_confirmation_at = CONFIRMED, datetime.now(timezone.utc)
    await session.commit()
    return {"cod_confirmation": CONFIRMED}


async def _expire_cod(session: AsyncSession, tenant_id: uuid.UUID, now: datetime) -> int:
    """24 hours without a reply: "Not confirmed", for the owner to decide. The order itself is never touched."""
    rows = (await session.execute(
        select(Order, m.WhatsAppMessage)
        .join(m.WhatsAppMessage, and_(m.WhatsAppMessage.order_id == Order.id, m.WhatsAppMessage.template == t.COD_CONFIRM))
        .where(Order.tenant_id == tenant_id, Order.cod_confirmation == WAITING)
        .with_for_update(of=Order).limit(500)
    )).all()  # fmt: skip
    marked = 0
    for order, msg in rows:
        if msg.status in (m.FAILED, m.SKIPPED):
            order.cod_confirmation = None  # never asked: don't blame the shopper
        elif msg.sent_at is not None and msg.sent_at <= now - COD_WAIT:
            order.cod_confirmation, order.cod_confirmation_at = NOT_CONFIRMED, now
            marked += 1
    return marked


# ------------------------------------------------- carts left behind


async def _carts(session: AsyncSession, tenant_id: uuid.UUID, now: datetime) -> int:
    """One reminder for each cart, only to a number that agreed to this store's offers."""
    from app.growth.router import _digits
    from app.users.models import User

    row = await service.settings_row(session, tenant_id)
    if not row.cart_reminders:
        return 0
    _, store, brand = await _brand(session, tenant_id)
    if store is None:
        return 0
    rows = (await session.execute(
        select(Cart, User.name, User.phone)
        .outerjoin(User, and_(User.id == Cart.customer_id, User.tenant_id == Cart.tenant_id))
        .where(
            Cart.tenant_id == tenant_id, Cart.status == CartStatus.ACTIVE.value,
            Cart.last_activity_at <= now - CART_AFTER, Cart.last_activity_at >= now - CART_UNTIL,
            exists().where(CartItem.cart_id == Cart.id),
            ~exists().where(m.WhatsAppMessage.dedupe_key == func.concat(f"{t.CART_REMINDER}:", Cart.id)),
        ).limit(500)
    )).all()  # fmt: skip
    queued = 0
    for cart, name, phone in rows:
        digits = _digits(cart.contact_phone or phone)
        to = f"+{digits}" if digits else None
        if to is None or not await service.agreed(session, tenant_id, to):
            continue
        # By the number on the parcel or the shopper's own: a gift goes to someone else's.
        theirs = or_(Order.delivery_phone == to, exists().where(User.id == Order.customer_id, User.tenant_id == Order.tenant_id, User.phone == to))
        bought = select(Order.id).where(Order.tenant_id == tenant_id, theirs, Order.created_at >= cart.last_activity_at - CART_AFTER)
        if await session.scalar(bought.limit(1)):
            continue
        queued += await service.enqueue(
            session, tenant_id, template=t.CART_REMINDER, kind=m.OFFER, to=to, key=f"{t.CART_REMINDER}:{cart.id}", now=now,
            params=[_first(cart.contact_name or name), brand], link=f"{store_url(store)}/cart",
        )  # fmt: skip
    return queued
