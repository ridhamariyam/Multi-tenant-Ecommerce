"""WhatsApp order requests: the storefront saves one; the store's dashboard confirms the payment."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Header, Query, Request, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.addresses.schemas import AddressCreate
from app.audit.dependencies import AUDITED
from app.audit.service import record_activity
from app.auth.dependencies import require_permission
from app.auth.permissions import Permission
from app.cart.router import CART_TOKEN_HEADER, MAX_CART_TOKEN_LENGTH
from app.cart.service import CartService
from app.core import rate_limit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.core.request_context import client_ip
from app.core.responses import ApiResponse, ok
from app.core.schemas import StrictModel
from app.orders.schemas import GuestContact
from app.subscriptions.constants import Feature
from app.subscriptions.entitlements import require_feature
from app.tenants.resolver import CurrentTenant
from app.users.models import User
from app.whatsapp_orders.service import WhatsAppOrderService

checkout_router = APIRouter(prefix="/checkout", tags=["Checkout"])
admin_router = APIRouter(prefix="/admin/whatsapp-orders", tags=["Admin-WhatsApp orders"], dependencies=AUDITED)


class WhatsAppRequestCreate(StrictModel):
    contact: GuestContact
    address: AddressCreate


class WhatsAppRequestCreated(BaseModel):
    request_number: str
    status: str
    total_amount: Decimal
    message: str
    whatsapp_url: str


class RequestItemRead(BaseModel):
    product_id: UUID
    variant_id: UUID
    product_name: str
    variant_name: str
    sku: str
    quantity: int
    unit_price: Decimal
    subtotal: Decimal


class WhatsAppRequestRead(BaseModel):
    id: UUID
    request_number: str
    status: str
    created_at: datetime
    expires_at: datetime
    customer_name: str
    customer_phone: str
    customer_email: str | None
    address: dict
    items: list[RequestItemRead]
    coupon_code: str | None
    subtotal: Decimal
    discount_amount: Decimal
    shipping_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    message: str
    has_proof: bool = False
    transaction_reference: str | None
    received_amount: Decimal | None
    payment_verified: bool
    order_id: UUID | None
    order_number: str | None = None
    confirmed_at: datetime | None
    cancelled_at: datetime | None
    cancel_reason: str | None


class ConfirmBody(BaseModel):
    transaction_reference: str = Field(max_length=100)
    received_amount: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    payment_verified: bool = False


class CancelBody(BaseModel):
    reason: str | None = Field(default=None, max_length=300)


def _digits(number: str) -> str | None:
    digits = "".join(c for c in (number or "") if c.isdigit())
    if len(digits) == 10:
        digits = f"91{digits}"
    return digits if 11 <= len(digits) <= 15 else None


async def _store_whatsapp(session: AsyncSession, tenant_id: UUID) -> tuple[str, str | None]:
    from app.cms.models import SiteSettings
    from app.stores.models import Store

    name = await session.scalar(select(Store.name).where(Store.tenant_id == tenant_id))
    number = await session.scalar(select(SiteSettings.whatsapp_number).where(SiteSettings.tenant_id == tenant_id))
    return name or "the store", _digits(number or "")


async def _read(session: AsyncSession, service: WhatsAppOrderService, req) -> WhatsAppRequestRead:
    from app.orders.models import Order
    from app.whatsapp_orders.service import thaw

    order_number = await session.scalar(select(Order.order_number).where(Order.id == req.order_id)) if req.order_id else None
    return WhatsAppRequestRead(
        id=req.id, request_number=req.request_number, status=req.status, created_at=req.created_at, expires_at=req.expires_at,
        customer_name=req.customer_name, customer_phone=req.customer_phone, customer_email=req.customer_email,
        address=req.address, items=[RequestItemRead(**{k: v for k, v in thaw(i).items() if k in RequestItemRead.model_fields}) for i in req.items],
        coupon_code=req.coupon_code, subtotal=req.subtotal, discount_amount=req.discount_amount, shipping_amount=req.shipping_amount,
        tax_amount=req.tax_amount, total_amount=req.total_amount, message=req.message, has_proof=await service.proof(req) is not None,
        transaction_reference=req.transaction_reference, received_amount=req.received_amount, payment_verified=req.payment_verified,
        order_id=req.order_id, order_number=order_number, confirmed_at=req.confirmed_at, cancelled_at=req.cancelled_at,
        cancel_reason=req.cancel_reason,
    )  # fmt: skip


# ------------------------------------------------------------------ storefront


@checkout_router.post(
    "/whatsapp-request",
    response_model=ApiResponse[WhatsAppRequestCreated],
    status_code=status.HTTP_201_CREATED,
    summary="Save the checkout as a WhatsApp order request (WA-…) and get the message to send",
)
async def create_whatsapp_request(
    request: Request,
    data: WhatsAppRequestCreate,
    tenant: CurrentTenant,
    cart_token: str = Header(alias=CART_TOKEN_HEADER, max_length=MAX_CART_TOKEN_LENGTH),
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=100),
    session: AsyncSession = Depends(get_db),
):
    await require_feature(session, tenant.id, Feature.WHATSAPP_ORDER_REQUESTS)
    await rate_limit.enforce_guest_checkout(str(tenant.id), client_ip(request), "cart:" + cart_token)
    store_name, number = await _store_whatsapp(session, tenant.id)
    if number is None:
        raise ConflictError("This store has no WhatsApp number yet.")
    cart = await CartService(session, tenant.id, guest_token=cart_token).active_cart()
    if cart is None:
        raise ConflictError("Your bag is empty.")
    req = await WhatsAppOrderService(session, tenant.id).create(
        cart=cart, contact=data.contact, address=data.address, client_key=idempotency_key, store_name=store_name
    )
    from urllib.parse import quote

    return ok(
        WhatsAppRequestCreated(
            request_number=req.request_number, status=req.status, total_amount=req.total_amount, message=req.message,
            whatsapp_url=f"https://wa.me/{number}?text={quote(req.message)}",
        ),  # fmt: skip
        message="Order request saved",
    )


# ------------------------------------------------------------------ dashboard

Viewer = Annotated[User, Depends(require_permission(Permission.ORDERS_VIEW, legacy_staff=True))]
Manager = Annotated[User, Depends(require_permission(Permission.ORDERS_MANAGE))]


@admin_router.get("", response_model=ApiResponse[list[WhatsAppRequestRead]], summary="WhatsApp order requests, newest first")
async def list_requests(
    user: Viewer,
    status_filter: Annotated[str | None, Query(alias="status", pattern="^(PENDING|CONFIRMED|CANCELLED|EXPIRED)$")] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    session: AsyncSession = Depends(get_db),
):
    await require_feature(session, user.tenant_id, Feature.WHATSAPP_ORDER_REQUESTS)
    service = WhatsAppOrderService(session, user.tenant_id)
    rows = await service.list(status=status_filter, q=q)
    return ok([await _read(session, service, r) for r in rows], message="WhatsApp order requests")


@admin_router.get("/{ref}", response_model=ApiResponse[WhatsAppRequestRead], summary="One request, by id or its WA- number")
async def get_request(ref: str, user: Viewer, session: AsyncSession = Depends(get_db)):
    await require_feature(session, user.tenant_id, Feature.WHATSAPP_ORDER_REQUESTS)
    service = WhatsAppOrderService(session, user.tenant_id)
    req = await service.get(ref)
    await session.commit()
    return ok(await _read(session, service, req), message="WhatsApp order request")


@admin_router.post("/{ref}/proof", response_model=ApiResponse[WhatsAppRequestRead], summary="Attach the payment screenshot (JPEG, PNG or WebP)")
async def upload_proof(ref: str, user: Manager, file: UploadFile = File(...), session: AsyncSession = Depends(get_db)):
    await require_feature(session, user.tenant_id, Feature.WHATSAPP_ORDER_REQUESTS)
    service = WhatsAppOrderService(session, user.tenant_id)
    data = await file.read(get_settings().max_upload_bytes + 1)
    req = await service.save_proof(ref, file.content_type or "", data, user.id)
    return ok(await _read(session, service, req), message="Screenshot saved")


@admin_router.get("/{ref}/proof", summary="The payment screenshot (only for this store's dashboard)")
async def get_proof(ref: str, user: Viewer, session: AsyncSession = Depends(get_db)) -> Response:
    await require_feature(session, user.tenant_id, Feature.WHATSAPP_ORDER_REQUESTS)
    service = WhatsAppOrderService(session, user.tenant_id)
    proof = await service.proof(await service.get(ref))
    if proof is None:
        raise NotFoundError("No screenshot yet")
    return Response(content=proof.data, media_type=proof.content_type,
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})  # fmt: skip


@admin_router.post("/{ref}/confirm", response_model=ApiResponse[WhatsAppRequestRead], summary="Payment checked: make the order")
async def confirm_request(ref: str, data: ConfirmBody, user: Manager, request: Request, session: AsyncSession = Depends(get_db)):
    await require_feature(session, user.tenant_id, Feature.WHATSAPP_ORDER_REQUESTS)
    service = WhatsAppOrderService(session, user.tenant_id)
    req = await service.confirm(
        ref, user=user, transaction_reference=data.transaction_reference, received_amount=data.received_amount,
        payment_verified=data.payment_verified,
    )  # fmt: skip
    await record_activity(
        session, user, "whatsapp_order.confirmed", "whatsapp_order_request", req.id,
        summary=f"{req.request_number}: payment checked, order made",
        changes={"transaction_reference": req.transaction_reference, "received_amount": str(req.received_amount)}, request=request,
    )  # fmt: skip
    return ok(await _read(session, service, req), message="Order created")


@admin_router.post("/{ref}/cancel", response_model=ApiResponse[WhatsAppRequestRead], summary="Cancel a request that was never paid")
async def cancel_request(ref: str, data: CancelBody, user: Manager, request: Request, session: AsyncSession = Depends(get_db)):
    await require_feature(session, user.tenant_id, Feature.WHATSAPP_ORDER_REQUESTS)
    service = WhatsAppOrderService(session, user.tenant_id)
    req = await service.cancel(ref, data.reason)
    await record_activity(session, user, "whatsapp_order.cancelled", "whatsapp_order_request", req.id,
                          summary=f"{req.request_number} cancelled", changes={"reason": req.cancel_reason}, request=request)  # fmt: skip
    return ok(await _read(session, service, req), message="Request cancelled")
