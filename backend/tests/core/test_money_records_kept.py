"""Payments, refunds and receipts are never deleted with their brand (migration c4e6a8b0d2f1)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.catalogue.models import Category
from app.commands.demo_boutique import OWNER_EMAIL, SLUG, reset
from app.merchants.models import MerchantAccount
from app.orders.constants import OrderStatus
from app.orders.models import Order
from app.payments.constants import PaymentProvider, PaymentPurpose, PaymentStatus
from app.payments.models import Payment
from app.subscriptions.models import PlanPayment, PlanRefund
from app.tenants.models import Tenant


async def _brand(session, slug: str, owner_email: str | None = None) -> Tenant:
    owner_id = None
    if owner_email:
        owner = MerchantAccount(email=owner_email, name="Owner", password_hash="x")
        session.add(owner)
        await session.flush()
        owner_id = owner.id
    tenant = Tenant(name=slug.title(), slug=slug, is_active=True, owner_account_id=owner_id)
    session.add(tenant)
    await session.flush()
    session.add(Category(tenant_id=tenant.id, name="Shirts"))
    await session.commit()
    return tenant


async def _order_payment(session, tenant: Tenant, make_user) -> Payment:
    customer = await make_user(tenant=tenant, phone=f"+9198{uuid4().int % 10**8:08d}")
    order = Order(
        tenant_id=tenant.id, customer_id=customer.id, order_number=f"ORD-{uuid4().hex[:10].upper()}",
        status=OrderStatus.PENDING.value, payment_status=PaymentStatus.PENDING.value,
        subtotal=Decimal("300.00"), discount_amount=Decimal("0.00"), shipping_amount=Decimal("0.00"),
        tax_amount=Decimal("0.00"), total_amount=Decimal("300.00"), delivery_name="Test",
        delivery_phone="+919876500009", delivery_address_line_1="1 Test Street", delivery_city="Testville",
        delivery_state="TS", delivery_postal_code="100001", delivery_country="IN",
    )  # fmt: skip
    session.add(order)
    await session.flush()
    payment = Payment(
        tenant_id=tenant.id, order_id=order.id, amount=Decimal("300.00"), status=PaymentStatus.PENDING.value,
        provider=PaymentProvider.COD.value, purpose=PaymentPurpose.FULL.value,
    )  # fmt: skip
    session.add(payment)
    await session.commit()
    return payment


async def _setup_fee(session, tenant: Tenant) -> PlanPayment:
    payment = PlanPayment(
        tenant_id=tenant.id, kind="setup_fee", amount=50000, setup_fee_amount=50000, provider="manual",
        reference=f"setup-{uuid4().hex[:8]}", paid_at=datetime.now(timezone.utc), receipt_number=f"ECM-{uuid4().hex[:8]}",
    )  # fmt: skip
    session.add(payment)
    await session.commit()
    return payment


async def _delete(session, tenant: Tenant) -> None:
    session.expunge_all()
    await session.execute(delete(Tenant).where(Tenant.id == tenant.id))
    await session.commit()


async def test_a_brand_with_a_plan_payment_cannot_be_deleted(session):
    brand = await _brand(session, "paid-brand")
    payment = await _setup_fee(session, brand)

    with pytest.raises(IntegrityError):
        await _delete(session, brand)
    await session.rollback()

    assert await session.scalar(select(PlanPayment.id).where(PlanPayment.id == payment.id)) == payment.id
    assert await session.scalar(select(Tenant.id).where(Tenant.id == brand.id)) == brand.id


async def test_a_brand_with_a_plan_refund_cannot_be_deleted(session):
    brand = await _brand(session, "refunded-brand")
    payment = await _setup_fee(session, brand)
    session.add(PlanRefund(
        tenant_id=brand.id, payment_id=payment.id, amount=100, refunded_at=datetime.now(timezone.utc),
        reason="test", recorded_by="ops@example.com",
    ))  # fmt: skip
    await session.commit()
    # Even with the payment's own delete rule out of the way, the refund keeps the brand.
    with pytest.raises(IntegrityError):
        await _delete(session, brand)
    await session.rollback()
    assert await session.scalar(select(func.count()).select_from(PlanRefund).where(PlanRefund.tenant_id == brand.id)) == 1


async def test_a_brand_with_a_shopper_payment_cannot_be_deleted(session, make_user):
    brand = await _brand(session, "shop-with-orders")
    payment = await _order_payment(session, brand, make_user)

    with pytest.raises(IntegrityError):
        await _delete(session, brand)
    await session.rollback()

    assert await session.scalar(select(Payment.id).where(Payment.id == payment.id)) == payment.id


async def test_an_order_with_a_payment_cannot_be_deleted(session, make_user):
    brand = await _brand(session, "order-kept")
    payment = await _order_payment(session, brand, make_user)

    session.expunge_all()
    with pytest.raises(IntegrityError):
        await session.execute(delete(Order).where(Order.id == payment.order_id))
        await session.commit()
    await session.rollback()


async def test_a_brand_without_money_records_can_still_be_deleted(session):
    brand = await _brand(session, "never-paid")

    await _delete(session, brand)

    assert await session.scalar(select(Tenant.id).where(Tenant.id == brand.id)) is None


async def test_demo_reset_still_works_when_the_demo_has_test_orders(session, make_user):
    demo = await _brand(session, SLUG, owner_email=OWNER_EMAIL)
    await _order_payment(session, demo, make_user)

    assert await reset(session) is True

    assert await session.scalar(select(Tenant.id).where(Tenant.id == demo.id)) is None
    assert await session.scalar(select(func.count()).select_from(Payment).where(Payment.tenant_id == demo.id)) == 0


async def test_demo_reset_refuses_when_the_demo_has_real_plan_payments(session):
    demo = await _brand(session, SLUG, owner_email=OWNER_EMAIL)
    await _setup_fee(session, demo)

    with pytest.raises(IntegrityError):
        await reset(session)
    await session.rollback()

    assert await session.scalar(select(Tenant.id).where(Tenant.id == demo.id)) == demo.id
