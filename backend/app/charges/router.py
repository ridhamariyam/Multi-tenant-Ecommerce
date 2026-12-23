"""One-time payments a store makes from its dashboard."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.brands.dependencies import BrandManager
from app.charges import build, purchases, service
from app.core.database import get_db
from app.core.responses import ApiResponse, ok
from app.tenants.resolver import CurrentTenant

router = APIRouter(prefix="/brand/charges", tags=["Billing"])


class CheckoutRead(BaseModel):
    order_id: str
    key_id: str
    amount: int
    currency: str
    label: str


class SignedPayment(BaseModel):
    razorpay_order_id: str = Field(max_length=64)
    razorpay_payment_id: str = Field(max_length=64)
    razorpay_signature: str = Field(max_length=200)


@router.post("/build", response_model=ApiResponse[CheckoutRead], summary="Pay the rest of a Custom build price")
async def pay_build(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    return ok(CheckoutRead(**await build.begin(session, tenant.id)), message="Ready to pay")


class TemplateChoice(BaseModel):
    model_config = {"extra": "forbid"}  # no price field: the server's list decides

    level: str = Field(max_length=30)


@router.post("/domain", response_model=ApiResponse[CheckoutRead], summary="Pay to connect an own domain (Basic; Pro includes it)")
async def buy_domain(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    return ok(CheckoutRead(**await purchases.begin(session, tenant.id, service.DOMAIN)), message="Ready to pay")


@router.post("/template", response_model=ApiResponse[CheckoutRead], summary="Pay for a template level, once")
async def buy_template(data: TemplateChoice, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    return ok(CheckoutRead(**await purchases.begin(session, tenant.id, service.TEMPLATE, data.level)), message="Ready to pay")


@router.post("/confirm", response_model=ApiResponse[dict], summary="Confirm a one-time payment after Razorpay's window closes")
async def confirm(data: SignedPayment, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    await service.confirm(
        session, tenant.id, order_id=data.razorpay_order_id, payment_id=data.razorpay_payment_id, signature=data.razorpay_signature
    )
    return ok({"paid": True}, message="Payment received")
