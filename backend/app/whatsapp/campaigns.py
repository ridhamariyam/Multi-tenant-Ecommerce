"""Offers to customers who agreed to them. The owner sees how many messages it takes before sending."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.orders.models import Order
from app.stores.service import store_url
from app.whatsapp import models as m
from app.whatsapp import service
from app.whatsapp.events import _brand, _first
from app.whatsapp.templates import OFFER_MESSAGE

AUDIENCES = {"ALL": "Everyone who agreed to offers", "ORDERED_90": "Those who also ordered in the last 90 days"}


def _people(tenant_id: uuid.UUID, audience: str):
    c = m.WhatsAppConsent
    query = select(c.phone, c.name).where(c.tenant_id == tenant_id, c.agreed_at.is_not(None), c.stopped_at.is_(None))
    if audience == "ORDERED_90":
        since = datetime.now(timezone.utc) - timedelta(days=90)
        query = query.where(exists().where(Order.tenant_id == tenant_id, Order.delivery_phone == c.phone, Order.created_at >= since))
    return query


async def cost(session: AsyncSession, tenant_id: uuid.UUID, audience: str) -> dict:
    """How many messages, how many are included, what the rest costs, and whether the wallet covers it."""
    if audience not in AUDIENCES:
        raise ValidationError("Choose who to send to.")
    people = int(await session.scalar(select(func.count()).select_from(_people(tenant_id, audience).subquery())) or 0)
    s = await service.stats(session, tenant_id)
    # Offers still waiting to go use up what is left first.
    waiting = int(await session.scalar(
        select(func.count()).where(m.WhatsAppMessage.tenant_id == tenant_id, m.WhatsAppMessage.kind == m.OFFER, m.WhatsAppMessage.status == m.PENDING)
    ) or 0)  # fmt: skip
    left = s["included"][m.OFFER]["left"]
    free = min(people, max(0, left - waiting))
    balance = max(0, s["balance"] - max(0, waiting - left) * s["prices"][m.OFFER])
    charge = (people - free) * s["prices"][m.OFFER]
    return {"messages": people, "included": free, "charge": charge, "balance": s["balance"], "enough": balance >= charge,
            "daily_limit": s["daily_limit"], "days": -(-people // s["daily_limit"])}  # fmt: skip


async def _get(session: AsyncSession, tenant_id: uuid.UUID, campaign_id: uuid.UUID, *, lock: bool = False) -> m.WhatsAppCampaign:
    query = select(m.WhatsAppCampaign).where(m.WhatsAppCampaign.tenant_id == tenant_id, m.WhatsAppCampaign.id == campaign_id)
    row = await session.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise NotFoundError("Campaign not found")
    return row


async def send(session: AsyncSession, tenant_id: uuid.UUID, campaign_id: uuid.UUID, expected: int) -> m.WhatsAppCampaign:
    """`expected`: the number of messages the owner saw. Commits."""
    row = await _get(session, tenant_id, campaign_id, lock=True)
    if row.status != m.DRAFT:
        raise ConflictError("This campaign was already sent.")
    now = await cost(session, tenant_id, row.audience)
    if not now["messages"]:
        raise ConflictError("Nobody has agreed to offers yet.")
    if now["messages"] != expected:
        raise ConflictError(f"This now takes {now['messages']} messages. Please check it again.")
    if not now["enough"]:
        raise ConflictError("Your wallet doesn't have enough for this. Add money first.")
    _, store, brand = await _brand(session, tenant_id)
    for phone, name in (await session.execute(_people(tenant_id, row.audience))).all():
        row.recipients += await service.enqueue(
            session, tenant_id, template=OFFER_MESSAGE, kind=m.OFFER, to=phone, key=f"campaign:{row.id}:{phone}", campaign_id=row.id,
            params=[_first(name), brand, row.body], link=store_url(store) if store else None,
        )  # fmt: skip
    # A large campaign goes out over several days (the daily limit): keep it alive that long.
    await session.execute(
        update(m.WhatsAppMessage).where(m.WhatsAppMessage.campaign_id == row.id)
        .values(expires_at=datetime.now(timezone.utc) + timedelta(days=now["days"] + 2))
    )  # fmt: skip
    row.status, row.sent_at = m.QUEUED, datetime.now(timezone.utc)
    await session.commit()
    return row


async def stop(session: AsyncSession, tenant_id: uuid.UUID, campaign_id: uuid.UUID) -> m.WhatsAppCampaign:
    """Messages that haven't gone yet never go. Commits."""
    row = await _get(session, tenant_id, campaign_id, lock=True)
    if row.status != m.QUEUED:
        raise ConflictError("This campaign isn't being sent.")
    await session.execute(
        update(m.WhatsAppMessage).where(m.WhatsAppMessage.campaign_id == row.id, m.WhatsAppMessage.status == m.PENDING)
        .values(status=m.SKIPPED, reason="You stopped this campaign")
    )  # fmt: skip
    row.status = m.STOPPED
    await session.commit()
    return row


async def results(session: AsyncSession, tenant_id: uuid.UUID) -> dict[uuid.UUID, dict[str, int]]:
    rows = await session.execute(
        select(m.WhatsAppMessage.campaign_id, m.WhatsAppMessage.status, func.count())
        .where(m.WhatsAppMessage.tenant_id == tenant_id, m.WhatsAppMessage.campaign_id.is_not(None))
        .group_by(m.WhatsAppMessage.campaign_id, m.WhatsAppMessage.status)
    )
    out: dict[uuid.UUID, dict[str, int]] = {}
    for campaign_id, status, n in rows.all():
        key = "sent" if status in (m.SENDING, m.SENT, m.DELIVERED, m.READ) else "waiting" if status == m.PENDING else "not_sent"
        counts = out.setdefault(campaign_id, {"sent": 0, "waiting": 0, "not_sent": 0})
        counts[key] += int(n)
    return out
