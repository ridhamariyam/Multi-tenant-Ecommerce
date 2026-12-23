"""Queueing, charging and sending WhatsApp messages.

What is included each month is used first, then the wallet. A message is charged once,
under a lock on the store's settings row, and that is saved before MSG91 is called:
- refused by MSG91, or reported undelivered: what it cost is given back, once;
- no clear answer: it may have gone, so it is kept as sent and never sent again.
With nothing left the message is skipped and the store carries on as normal.
"""

from __future__ import annotations

import logging
import re
import secrets
import uuid
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import flags
from app.core.exceptions import PermissionDeniedError, ValidationError
from app.lifecycle.service import IST
from app.whatsapp import models as m
from app.whatsapp import provider
from app.whatsapp.templates import TEMPLATES

log = logging.getLogger(__name__)
INCLUDED = {m.OFFER: 200, m.ORDER: 2000}  # a month
MIN_TOPUP, MAX_TOPUP = 20000, 5000000  # paise
OFFER_HOURS = (time(9), time(21))  # offers reach shoppers only between these, in India
STUCK = timedelta(minutes=10)
MAX_ATTEMPTS = 5
LIFE = {m.ORDER: timedelta(hours=24), m.OFFER: timedelta(hours=72), m.PLATFORM: timedelta(hours=24)}
E164 = re.compile(r"^\+[1-9][0-9]{7,14}$")
EMPTY = "This month's messages and the wallet are used up"


def on() -> bool:
    return flags.enabled(flags.PlatformFlag.WHATSAPP_API)


async def allowed(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    """Pro and Custom only: Basic never has any WhatsApp message feature."""
    from app.subscriptions.entitlements import get_entitlements, is_basic

    if not on() or await is_basic(session, tenant_id):
        return False
    return not (await get_entitlements(session, tenant_id)).trialing


async def require(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    flags.require_enabled(flags.PlatformFlag.WHATSAPP_API)
    if not await allowed(session, tenant_id):
        raise PermissionDeniedError("WhatsApp messages are part of Pro.")


async def settings_row(session: AsyncSession, tenant_id: uuid.UUID, *, lock: bool = False) -> m.WhatsAppSettings:
    await session.execute(
        insert(m.WhatsAppSettings).values(id=uuid.uuid4(), tenant_id=tenant_id).on_conflict_do_nothing(constraint="uq_whatsapp_settings_tenant_id")
    )
    query = select(m.WhatsAppSettings).where(m.WhatsAppSettings.tenant_id == tenant_id).execution_options(populate_existing=True)
    return await session.scalar(query.with_for_update() if lock else query)


async def prices(session: AsyncSession) -> dict[str, int]:
    from app.client_links.prices import items

    listed = await items(session)
    return {m.OFFER: listed["whatsapp:offer"].amount, m.ORDER: listed["whatsapp:order"].amount}


def period_of(now: datetime) -> str:
    return f"{now.astimezone(IST):%Y-%m}"


async def used(session: AsyncSession, tenant_id: uuid.UUID, now: datetime) -> dict[str, int]:
    """This month's messages taken from what is included."""
    rows = await session.execute(
        select(m.WhatsAppMessage.kind, func.count())
        .where(m.WhatsAppMessage.tenant_id == tenant_id, m.WhatsAppMessage.period == period_of(now),
               m.WhatsAppMessage.charge == m.ALLOWANCE, m.WhatsAppMessage.refunded_at.is_(None))
        .group_by(m.WhatsAppMessage.kind)
    )  # fmt: skip
    found = {kind: int(n) for kind, n in rows.all()}
    return {kind: found.get(kind, 0) for kind in INCLUDED}


async def sent_today(session: AsyncSession, tenant_id: uuid.UUID, now: datetime) -> int:
    return int(await session.scalar(
        select(func.count()).where(m.WhatsAppMessage.tenant_id == tenant_id, m.WhatsAppMessage.charged_on == now.astimezone(IST).date(),
                                   m.WhatsAppMessage.kind != m.PLATFORM, m.WhatsAppMessage.refunded_at.is_(None))
    ) or 0)  # fmt: skip


# ---------------------------------------------------------------- queueing


def _value(text: str, most: int = 500) -> str:
    """WhatsApp refuses new lines, tabs and long gaps inside a value."""
    return re.sub(r"\s+", " ", str(text)).strip()[:most] or "-"


async def enqueue(
    session: AsyncSession, tenant_id: uuid.UUID, *, template: str, kind: str, to: str | None, params: list[str], key: str,
    link: str | None = None, order_id: uuid.UUID | None = None, campaign_id: uuid.UUID | None = None, now: datetime | None = None,
) -> bool:  # fmt: skip
    """Add one message, unless this `key` was added before. Caller commits."""
    if not to or not E164.match(to):
        return False
    if len(params) != TEMPLATES[template].values:
        raise ValueError(f"{template} takes {TEMPLATES[template].values} values")
    now = now or datetime.now(timezone.utc)
    done = await session.execute(
        insert(m.WhatsAppMessage)
        .values(
            id=uuid.uuid4(), tenant_id=tenant_id, kind=kind, template=template, to_phone=to, params=[_value(p) for p in params], dedupe_key=key,
            link_code=secrets.token_urlsafe(12) if link else None, link_url=link, order_id=order_id, campaign_id=campaign_id,
            status=m.PENDING, send_after=now, expires_at=now + LIFE[kind],
        )
        .on_conflict_do_nothing(constraint="uq_whatsapp_messages_dedupe_key")
        .returning(m.WhatsAppMessage.id)
    )  # fmt: skip
    return done.scalar() is not None


# ---------------------------------------------------------------- charging


async def _move(session: AsyncSession, row: m.WhatsAppSettings, kind: str, amount: int, reference: str) -> None:
    row.balance += amount
    session.add(m.WhatsAppWalletEntry(tenant_id=row.tenant_id, kind=kind, amount=amount, balance_after=row.balance, reference=reference))


async def _charge(session: AsyncSession, msg: m.WhatsAppMessage, now: datetime) -> str | None:
    """Pay for one message; None when paid (now or before), else "empty" or "limit". Does not commit."""
    if msg.charge is not None and msg.refunded_at is None:
        return None
    if msg.kind == m.PLATFORM:
        msg.charge = m.FREE
        return None
    row = await settings_row(session, msg.tenant_id, lock=True)
    if await sent_today(session, msg.tenant_id, now) >= row.daily_limit:
        return "limit"
    if (await used(session, msg.tenant_id, now))[msg.kind] < INCLUDED[msg.kind]:
        msg.charge, msg.price = m.ALLOWANCE, 0
    else:
        price = (await prices(session))[msg.kind]
        if row.balance < price:
            await _tell_low(session, row, now)
            return "empty"
        msg.charge, msg.price = m.WALLET, price
        if price:
            await _move(session, row, m.CHARGE, -price, f"charge:{msg.id}:{msg.attempts}")
        if row.balance < row.low_balance:
            await _tell_low(session, row, now)
    msg.period, msg.charged_on, msg.refunded_at = period_of(now), now.astimezone(IST).date(), None
    await session.flush()
    return None


async def give_back(session: AsyncSession, msg: m.WhatsAppMessage, now: datetime) -> None:
    """The message was not delivered: return what it cost, once. Caller holds a lock on `msg`, and commits."""
    if msg.charge in (None, m.FREE) or msg.refunded_at is not None:
        return
    if msg.charge == m.WALLET and msg.price:
        row = await settings_row(session, msg.tenant_id, lock=True)
        await _move(session, row, m.REFUND, msg.price, f"refund:{msg.id}:{msg.attempts}")
    msg.refunded_at = now
    await session.flush()


async def _tell_low(session: AsyncSession, row: m.WhatsAppSettings, now: datetime) -> None:
    from app.notifications.client_notices import whatsapp_balance_low

    if row.low_alert_at is None:
        row.low_alert_at = now
        await whatsapp_balance_low(session, row.tenant_id, row.balance, f"whatsapp-low:{row.tenant_id}:{now:%Y%m%d%H%M%S}")


async def top_up(session: AsyncSession, tenant_id: uuid.UUID, amount: int, reference: str) -> None:
    """Paid for (app.whatsapp.wallet). Caller commits."""
    row = await settings_row(session, tenant_id, lock=True)
    await _move(session, row, m.TOPUP, amount, reference)
    row.low_alert_at = None
    await session.flush()


# ---------------------------------------------------------------- sending


def _offer_time(now: datetime) -> datetime:
    """`now`, or the next morning when it is too late or too early for an offer."""
    local = now.astimezone(IST)
    if OFFER_HOURS[0] <= local.time() < OFFER_HOURS[1]:
        return now
    day = local.date() + timedelta(days=1 if local.time() >= OFFER_HOURS[1] else 0)
    return datetime.combine(day, OFFER_HOURS[0], IST).astimezone(timezone.utc)


def _tomorrow(now: datetime) -> datetime:
    return datetime.combine(now.astimezone(IST).date() + timedelta(days=1), OFFER_HOURS[0], IST).astimezone(timezone.utc)


def _skip(msg: m.WhatsAppMessage, reason: str) -> str:
    msg.status, msg.reason = m.SKIPPED, reason
    return "skipped"


async def _prepare(session: AsyncSession, msg: m.WhatsAppMessage, now: datetime) -> str:
    """Decide on one due message, under its lock: "send", "later" or "skipped"."""
    if msg.expires_at <= now:
        return _skip(msg, "Too late to be useful")
    if msg.kind != m.PLATFORM and not await allowed(session, msg.tenant_id):
        return _skip(msg, "WhatsApp messages are not in this store's plan")
    if msg.kind == m.OFFER:
        if not await agreed(session, msg.tenant_id, msg.to_phone):
            return _skip(msg, "Stopped offers")
        if (when := _offer_time(now)) > now:
            msg.send_after = when
            return "later"
    problem = await _charge(session, msg, now)
    if problem == "limit":
        msg.send_after = _tomorrow(now)
        return "later"
    if problem == "empty":
        return _skip(msg, EMPTY)
    msg.status, msg.started_at, msg.attempts = m.SENDING, now, msg.attempts + 1
    return "send"


async def send_due(session: AsyncSession, *, limit: int = 100, now: datetime | None = None) -> dict[str, int]:
    """Send what is due, one at a time. Commits. The scheduler runs this every 30 seconds."""
    now = now or datetime.now(timezone.utc)
    out = {"sent": 0, "failed": 0, "skipped": 0, "later": 0}
    if not on() or not provider.ready():
        return out
    # Stopped halfway (a restart): it may have gone, so it is not sent again.
    await session.execute(
        update(m.WhatsAppMessage).where(m.WhatsAppMessage.status == m.SENDING, m.WhatsAppMessage.started_at < now - STUCK)
        .values(status=m.SENT, sent_at=now, reason="No clear answer from MSG91")
    )  # fmt: skip
    await session.commit()
    ids = (await session.scalars(
        select(m.WhatsAppMessage.id).where(m.WhatsAppMessage.status == m.PENDING, m.WhatsAppMessage.send_after <= now)
        # Order messages before offers, so a campaign never holds up a shopper's order.
        .order_by((m.WhatsAppMessage.kind == m.OFFER), m.WhatsAppMessage.send_after).limit(limit)
    )).all()  # fmt: skip
    for message_id in ids:
        try:
            out[await _send_one(session, message_id, now)] += 1
        except Exception:  # noqa: BLE001 - one message must not stop the others
            await session.rollback()
            log.exception("whatsapp message failed", extra={"message_id": str(message_id)})
            out["failed"] += 1
    return out


async def _locked(session: AsyncSession, message_id: uuid.UUID, status: str, *, skip: bool = False) -> m.WhatsAppMessage | None:
    return await session.scalar(
        select(m.WhatsAppMessage).where(m.WhatsAppMessage.id == message_id, m.WhatsAppMessage.status == status)
        .with_for_update(skip_locked=skip).execution_options(populate_existing=True)
    )  # fmt: skip


async def _send_one(session: AsyncSession, message_id: uuid.UUID, now: datetime) -> str:
    msg = await _locked(session, message_id, m.PENDING, skip=True)
    if msg is None:  # another process has it
        await session.rollback()
        return "later"
    what = await _prepare(session, msg, now)
    call = (msg.template, msg.to_phone, list(msg.params), msg.link_code)
    await session.commit()  # the charge is saved before MSG91 is called
    if what != "send":
        return what
    sent_id, reason, retry, failed = None, None, False, False
    try:
        sent_id = await provider.send(*call)
    except provider.NotSent as exc:
        reason, retry, failed = exc.reason, exc.retry, True
    except provider.Unknown as exc:
        reason = f"No clear answer from MSG91 ({exc})"
    msg = await _locked(session, message_id, m.SENDING)
    if msg is None:  # its delivery report came first
        await session.rollback()
        return "sent"
    msg.reason = reason[:300] if reason else None
    if not failed:
        msg.status, msg.sent_at, msg.provider_id = m.SENT, now, sent_id
    else:
        await give_back(session, msg, now)
        if retry and msg.attempts < MAX_ATTEMPTS:
            msg.status, msg.send_after = m.PENDING, now + timedelta(minutes=2**msg.attempts)
        else:
            msg.status = m.FAILED
    await session.commit()
    return "failed" if failed else "sent"


# ---------------------------------------------------------------- consent


async def agreed(session: AsyncSession, tenant_id: uuid.UUID, phone: str) -> bool:
    c = m.WhatsAppConsent
    return await session.scalar(
        select(c.id).where(c.tenant_id == tenant_id, c.phone == phone, c.agreed_at.is_not(None), c.stopped_at.is_(None))
    ) is not None  # fmt: skip


async def agree(session: AsyncSession, tenant_id: uuid.UUID, phone: str, name: str | None, source: str) -> None:
    """The shopper ticked the box. Caller commits."""
    if not E164.match(phone or ""):
        return
    values = {"name": (name or "")[:150] or None, "agreed_at": datetime.now(timezone.utc), "source": source, "stopped_at": None}
    await session.execute(
        insert(m.WhatsAppConsent).values(id=uuid.uuid4(), tenant_id=tenant_id, phone=phone, **values)
        .on_conflict_do_update(constraint="uq_whatsapp_consents_tenant_phone", set_=values)
    )  # fmt: skip


async def untick(session: AsyncSession, tenant_id: uuid.UUID, phone: str) -> None:
    """The shopper ticked the box, then took it back before ordering. A yes given with an order stays. Caller commits."""
    c = m.WhatsAppConsent
    await session.execute(
        update(c).where(c.tenant_id == tenant_id, c.phone == phone, c.source == "cart", c.stopped_at.is_(None)).values(stopped_at=datetime.now(timezone.utc))
    )


async def stop(session: AsyncSession, phone: str, tenant_id: uuid.UUID | None = None) -> int:
    """No more offers: from one store, or from every store when we can't tell which was meant. Caller commits."""
    c = m.WhatsAppConsent
    where = [c.phone == phone, c.stopped_at.is_(None)] + ([c.tenant_id == tenant_id] if tenant_id else [])
    done = await session.execute(update(c).where(*where).values(stopped_at=datetime.now(timezone.utc)))
    return done.rowcount


# ---------------------------------------------------------------- webhook

RANK = {m.SENDING: 0, m.SENT: 1, m.DELIVERED: 2, m.READ: 3}
STOP_WORDS = {"stop", "stop offers", "unsubscribe", "cancel offers"}


async def handle_report(session: AsyncSession, data: dict, now: datetime | None = None) -> str:
    """One delivery report or one reply from MSG91. Repeats are harmless. Commits."""
    import json

    now = now or datetime.now(timezone.utc)
    m_, digits = m.WhatsAppMessage, re.sub(r"\D", "", str(data.get("customerNumber") or ""))
    phone = f"+{digits}"
    if str(data.get("direction")) == "0" or data.get("button") or (data.get("messages") and not data.get("campaignRequestId")):
        button = data.get("button")
        if isinstance(button, str) and button:
            try:
                button = json.loads(button)
            except ValueError:
                button = {"text": button}
        said = str((button or {}).get("payload") or (button or {}).get("text") or data.get("text") or "").strip().lower().rstrip(".!")
        if not digits or said not in STOP_WORDS:
            return "ignored"
        # A reply names the message it answers; that message names the store.
        replied = str(data.get("replyMsgId") or "")
        tenant_id = await session.scalar(select(m_.tenant_id).where(m_.wa_id == replied)) if replied else None
        await stop(session, phone, tenant_id)
        await session.commit()
        return "stopped"
    request_id, event = str(data.get("requestId") or ""), str(data.get("eventName") or "").lower()
    status = {"sent": m.SENT, "delivered": m.DELIVERED, "read": m.READ, "failed": m.FAILED}.get(event)
    if not request_id or status is None:
        return "ignored"
    msg = await session.scalar(select(m_).where(m_.provider_id == request_id, m_.to_phone == phone).with_for_update())
    if msg is None:
        await session.rollback()
        return "unknown"
    if data.get("uuid"):
        msg.wa_id = str(data["uuid"])[:200]
    if status == m.FAILED:
        if msg.status not in (m.DELIVERED, m.READ, m.FAILED):  # a late "failed" never undoes a delivery
            msg.status, msg.reason = m.FAILED, str(data.get("reason") or "Not delivered")[:300]
            await give_back(session, msg, now)
    elif msg.status in RANK and RANK[status] > RANK[msg.status]:
        msg.status = status
    await session.commit()
    return "recorded"


async def stats(session: AsyncSession, tenant_id: uuid.UUID, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    row, taken = await settings_row(session, tenant_id), await used(session, tenant_id, now)
    return {
        "balance": row.balance, "daily_limit": row.daily_limit, "low_balance": row.low_balance, "sent_today": await sent_today(session, tenant_id, now),
        "included": {k: {"total": n, "used": taken[k], "left": max(0, n - taken[k])} for k, n in INCLUDED.items()},
        "prices": await prices(session), "min_top_up": MIN_TOPUP, "running_low": row.low_alert_at is not None,
    }  # fmt: skip


def check_top_up(amount: int) -> int:
    if amount < MIN_TOPUP:
        raise ValidationError(f"Add at least ₹{MIN_TOPUP // 100}.")
    if amount > MAX_TOPUP or amount % 100:
        raise ValidationError(f"Add a whole amount up to ₹{MAX_TOPUP // 100:,}.")
    return amount

