"""WhatsApp messages: the owner's screens, the shopper's confirm and stop pages, message links and MSG91's webhook."""

from __future__ import annotations

import hmac
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.dependencies import AUDITED
from app.brands.dependencies import BrandManager
from app.core import rate_limit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.error_codes import ShipmentErrorCode
from app.core.exceptions import AuthenticationError, NotFoundError, ValidationError
from app.core.flags import PlatformFlag, enabled, flag_required
from app.core.request_context import client_ip
from app.core.responses import ApiResponse, ok
from app.tenants.resolver import CurrentTenant
from app.whatsapp import campaigns, events, provider, service, wallet
from app.whatsapp import models as m

router = APIRouter(prefix="/brand/whatsapp", tags=["WhatsApp messages"], dependencies=AUDITED)
public_router = APIRouter(prefix="/storefront/whatsapp", tags=["WhatsApp messages"])
hook_router = APIRouter(prefix="/whatsapp", tags=["WhatsApp messages"], dependencies=[flag_required(PlatformFlag.WHATSAPP_API)])
MAX_BODY = 256 * 1024


class SettingsWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_updates: bool | None = None
    cod_confirmation: bool | None = None
    cart_reminders: bool | None = None
    daily_summary: bool | None = None
    daily_limit: int | None = Field(default=None, ge=1, le=100000)
    low_balance: int | None = Field(default=None, ge=0, le=10000000)


class TopUp(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: int  # paise


class CampaignWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    body: str = Field(min_length=1, max_length=500)
    audience: Literal["ALL", "ORDERED_90"] = "ALL"

    @field_validator("name", "body")
    @classmethod
    def _strip(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class CampaignSend(BaseModel):
    model_config = ConfigDict(extra="forbid")
    messages: int = Field(ge=1)


class Token(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=10, max_length=200)


async def _overview(session: AsyncSession, tenant_id: UUID) -> dict:
    from app.subscriptions.entitlements import is_basic

    pro = not await is_basic(session, tenant_id)
    row = await service.settings_row(session, tenant_id)
    keys = ("order_updates", "cod_confirmation", "cart_reminders", "daily_summary")
    messages = await service.stats(session, tenant_id) if await service.allowed(session, tenant_id) else None
    await session.commit()
    return {
        "available": pro, "sending": provider.ready(), "messages": messages, "daily_summary_available": pro and enabled(PlatformFlag.DAILY_SUMMARY),
        "settings": {k: getattr(row, k) for k in keys},
    }  # fmt: skip


@router.get("", response_model=ApiResponse[dict], summary="What is switched on, what is left this month and the wallet")
async def overview(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    return ok(await _overview(session, tenant.id), message="WhatsApp messages")


@router.put("/settings", response_model=ApiResponse[dict], summary="Choose what is sent")
async def save_settings(data: SettingsWrite, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    values = data.model_dump(exclude_none=True)
    if set(values) - {"daily_summary"}:
        await service.require(session, tenant.id)
    if "daily_summary" in values:
        from app.core.exceptions import PermissionDeniedError
        from app.core.flags import require_enabled
        from app.subscriptions.entitlements import is_basic

        require_enabled(PlatformFlag.DAILY_SUMMARY)
        if await is_basic(session, tenant.id):
            raise PermissionDeniedError("The daily summary is part of Pro.")
    row, now = await service.settings_row(session, tenant.id, lock=True), datetime.now(timezone.utc)
    for key in ("order_updates", "cod_confirmation"):
        if values.get(key) and not getattr(row, key):
            setattr(row, f"{key}_since", now)  # orders placed before this are never messaged
    for key, value in values.items():
        setattr(row, key, value)
    await session.commit()
    return ok(await _overview(session, tenant.id), message="Saved")


@router.post("/top-up", response_model=ApiResponse[dict], summary="Add money for messages")
async def top_up(data: TopUp, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    return ok(await wallet.begin(session, tenant.id, data.amount), message="Continue to payment")


@router.get("/wallet", response_model=ApiResponse[list[dict]], summary="Money added to the wallet, and what it was used for")
async def wallet_entries(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    e = m.WhatsAppWalletEntry
    rows = (await session.scalars(select(e).where(e.tenant_id == tenant.id).order_by(e.created_at.desc()).limit(50))).all()
    return ok([{"id": str(r.id), "kind": r.kind, "amount": r.amount, "balance_after": r.balance_after, "at": r.created_at} for r in rows], message="Wallet")


@router.get("/messages", response_model=ApiResponse[list[dict]], summary="The latest messages, and why any wasn't sent")
async def messages(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    w = m.WhatsAppMessage
    rows = (await session.scalars(select(w).where(w.tenant_id == tenant.id, w.kind != m.PLATFORM).order_by(w.created_at.desc()).limit(50))).all()
    return ok([
        {"id": str(r.id), "template": r.template, "to": r.to_phone, "status": r.status, "reason": r.reason, "price": 0 if r.refunded_at else r.price, "at": r.created_at}
        for r in rows
    ], message="Messages")  # fmt: skip


def _campaign(row: m.WhatsAppCampaign, counts: dict | None = None) -> dict:
    return {"id": str(row.id), "name": row.name, "body": row.body, "audience": row.audience, "status": row.status, "recipients": row.recipients,
            "sent_at": row.sent_at, "created_at": row.created_at, "results": counts}  # fmt: skip


@router.get("/campaigns", response_model=ApiResponse[list[dict]], summary="Offer campaigns")
async def list_campaigns(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    await service.require(session, tenant.id)
    c = m.WhatsAppCampaign
    rows = (await session.scalars(select(c).where(c.tenant_id == tenant.id).order_by(c.created_at.desc()).limit(100))).all()
    counts = await campaigns.results(session, tenant.id)
    return ok([_campaign(r, counts.get(r.id)) for r in rows], message="Campaigns")


@router.post("/campaigns", response_model=ApiResponse[dict], status_code=201, summary="Write a campaign (nothing is sent yet)")
async def create_campaign(data: CampaignWrite, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    await service.require(session, tenant.id)
    row = m.WhatsAppCampaign(tenant_id=tenant.id, **data.model_dump())
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return ok(_campaign(row), message="Saved. Nothing is sent yet.")


@router.get("/campaigns/cost", response_model=ApiResponse[dict], summary="How many messages a campaign takes, and what it costs")
async def campaign_cost(tenant: CurrentTenant, user: BrandManager, audience: str = "ALL", session: AsyncSession = Depends(get_db)):
    await service.require(session, tenant.id)
    return ok(await campaigns.cost(session, tenant.id, audience), message="Cost")


@router.post("/campaigns/{campaign_id}/send", response_model=ApiResponse[dict], summary="Send it, for the number of messages shown")
async def send_campaign(campaign_id: UUID, data: CampaignSend, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    await service.require(session, tenant.id)
    return ok(_campaign(await campaigns.send(session, tenant.id, campaign_id, data.messages)), message="Sending")


@router.post("/campaigns/{campaign_id}/stop", response_model=ApiResponse[dict], summary="Stop what hasn't been sent yet")
async def stop_campaign(campaign_id: UUID, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    return ok(_campaign(await campaigns.stop(session, tenant.id, campaign_id)), message="Stopped")


@router.post("/cod/{order_id}/confirm", response_model=ApiResponse[dict], summary="The store spoke to the shopper and marks the cash order confirmed")
async def mark_cod_confirmed(order_id: UUID, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    return ok(await events.mark_confirmed(session, tenant.id, order_id), message="Marked as confirmed")


# ---------------------------------------------------------------- shoppers


async def _slow_down(request: Request, what: str) -> None:
    s = get_settings()
    await rate_limit.enforce(what, client_ip(request), limit=s.order_tracking_rate_limit_attempts, window_seconds=s.commerce_rate_limit_window_seconds)


@public_router.post("/cod/view", response_model=ApiResponse[dict], summary="The cash order a confirm link is for")
async def view_cod(data: Token, request: Request, tenant: CurrentTenant, session: AsyncSession = Depends(get_db)):
    await _slow_down(request, "cod-confirm")
    return ok(await events.cod_view(session, tenant, data.token), message="Order")


@public_router.post("/cod/confirm", response_model=ApiResponse[dict], summary="The shopper confirms a cash order")
async def confirm_cod(data: Token, request: Request, tenant: CurrentTenant, session: AsyncSession = Depends(get_db)):
    await _slow_down(request, "cod-confirm")
    return ok(await events.cod_confirm(session, tenant, data.token), message="Thank you")


# ---------------------------------------------------------------- links and MSG91


@hook_router.get("/links/{code}", response_model=ApiResponse[dict], summary="Where a message's button goes")
async def message_link(code: str, request: Request, session: AsyncSession = Depends(get_db)):
    await _slow_down(request, "whatsapp-link")
    url = await session.scalar(select(m.WhatsAppMessage.link_url).where(m.WhatsAppMessage.link_code == code[:32]))
    if not url:
        raise NotFoundError("This link is not valid.")
    return ok({"url": url}, message="Link")


@hook_router.post("/webhook", response_model=ApiResponse[dict], summary="MSG91 delivery reports and replies (x-ecommee-key header)")
async def webhook(request: Request, key: str | None = Header(default=None, alias="x-ecommee-key"), session: AsyncSession = Depends(get_db)):
    import json

    expected = get_settings().msg91_webhook_key
    if not expected or not key or not hmac.compare_digest(key.encode(), expected.encode()):
        raise AuthenticationError("Invalid webhook key", error_code=ShipmentErrorCode.WEBHOOK_UNAUTHORIZED)
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > MAX_BODY:
            raise ValidationError("Too large")
    try:
        data = json.loads(bytes(raw))
    except ValueError as exc:
        raise ValidationError("Not JSON") from exc
    reports = data if isinstance(data, list) else [data]
    return ok({"results": [await service.handle_report(session, r) for r in reports[:500] if isinstance(r, dict)]}, message="Received")
