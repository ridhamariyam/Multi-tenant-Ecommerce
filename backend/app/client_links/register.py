"""A client link is paid: make the store, with everything they filled in. Runs inside the payment's own transaction.

Nothing here is reached from the browser: only from Razorpay's verified webhook, or our
regular check of the same payment. If any step fails, all of it is undone and Razorpay
sends the payment again.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.charges.models import ChargeOrder
from app.charges.service import Handler, give
from app.client_links.models import ME, PARTNER, ClientLink, CustomRequest
from app.core.exceptions import AppError, ValidationError


async def _settled(session: AsyncSession, row: ChargeOrder) -> bool:
    return await session.scalar(select(ClientLink.paid_at).where(ClientLink.id == row.link_id).with_for_update()) is not None


async def _free_address(session: AsyncSession, shop_name: str) -> str:
    """An address from the shop's name that is neither taken nor reserved."""
    from app.brands.service import SLUG_MAX_LENGTH
    from app.core.slugs import slugify, with_suffix
    from app.stores.service import check_subdomain_available
    from app.tenants.models import Tenant

    base = slugify(shop_name, SLUG_MAX_LENGTH, "shop")
    base = base if len(base) > 1 else f"{base}-shop"
    for n in range(1, 200):
        candidate = base if n == 1 else with_suffix(base, n, SLUG_MAX_LENGTH)
        try:
            await check_subdomain_available(session, candidate)
        except AppError:
            continue
        if await session.scalar(select(Tenant.id).where(Tenant.slug == candidate)) is None:
            return candidate
    raise ValidationError("No free store address for that name")


async def _owner(session: AsyncSession, link: ClientLink):
    """(the owner's account, whether it is new). A new one has a random password nobody is told."""
    from app.auth.security import hash_password
    from app.merchants.models import MerchantAccount

    account = await session.scalar(select(MerchantAccount).where(MerchantAccount.email == link.email))
    if account is not None:
        account.phone = account.phone or f"+{link.whatsapp}"
        return account, False
    account = MerchantAccount(
        email=link.email, name=link.client_name, phone=f"+{link.whatsapp}", password_hash=await hash_password(secrets.token_urlsafe(32))
    )
    session.add(account)
    await session.flush()
    return account, True


async def _custom_terms(session: AsyncSession, tenant_id: uuid.UUID, details: dict) -> None:
    """The quote becomes the store's own terms: Pro's limits and features at the quoted prices."""
    from app.subscriptions.constants import LIMIT_COLUMNS
    from app.subscriptions.models import CustomPlanTerms
    from app.subscriptions.service import plan_by_code

    pro, custom = await plan_by_code(session, "PRO"), details["custom"]
    session.add(CustomPlanTerms(
        tenant_id=tenant_id, monthly_price=custom["monthly"] or 0, yearly_price=custom["yearly"] or 0, setup_fee=custom["setup"],
        features=dict(pro.features or {}), updated_by="client link", note=custom["included"],
        **{column: getattr(pro, column) for column in LIMIT_COLUMNS.values()},
    ))  # fmt: skip
    await session.flush()


async def _found_by(session: AsyncSession, link: ClientLink, tenant_id: uuid.UUID, setup) -> None:
    """Record who found the client. Nobody earns by itself: "Commission to be decided"."""
    from app.partners.models import CustomerAttribution, Partner

    setup.commission_on_hold = link.found_by != ME
    setup.salesperson_id = link.salesperson_id
    if link.found_by == PARTNER and link.partner_id is not None:
        code = await session.scalar(select(Partner.referral_code).where(Partner.id == link.partner_id))
        session.add(CustomerAttribution(
            tenant_id=tenant_id, partner_id=link.partner_id, code_used=code, source="admin", assigned_by=link.created_by, note="Client link",
        ))  # fmt: skip


async def _apply(session: AsyncSession, row: ChargeOrder, payment_id: str, paid_at: datetime) -> uuid.UUID:
    from app.brands.schemas import BrandRegister
    from app.brands.service import BrandService
    from app.lifecycle.models import NOTE_NEW_CLIENT
    from app.lifecycle.service import IST, get_setup, notify
    from app.notifications import password_reset
    from app.onboarding.models import SUBMITTED, StoreApplication
    from app.subscriptions import extras
    from app.subscriptions.models import PaymentKind
    from app.subscriptions.payments import record_charge, record_payment
    from app.subscriptions.service import with_plan_tax

    link = await session.scalar(select(ClientLink).where(ClientLink.id == row.link_id).with_for_update())
    bought = row.details
    account, new = await _owner(session, link)
    address = await _free_address(session, link.shop_name)
    registered = await BrandService(session, account).register(
        BrandRegister(name=link.shop_name, slug=address, subdomain=address, contact_email=link.email, phone=f"+{link.whatsapp}"), commit=False
    )
    tenant_id = registered.brand.id
    if "custom" in bought:
        await _custom_terms(session, tenant_id, bought)
    setup = await get_setup(session, tenant_id, lock=True)
    await _found_by(session, link, tenant_id, setup)  # before the payment, so it earns nothing

    # One Razorpay payment, kept as what it paid for: the plan with its setup fee, and each one-time item.
    rest = row.amount
    for key, kind, price in (("template", PaymentKind.TEMPLATE, bought["level_price"]), ("domain", PaymentKind.DOMAIN_SERVICE, bought["domain_price"])):
        if price:
            _, amount = await with_plan_tax(session, price)
            rest -= amount
            await record_charge(
                session, tenant_id, kind=kind, amount=amount, paid_at=paid_at, reference=f"{payment_id}:{key}", provider="razorpay",
                note="Paid online with the first payment", tell=False,
            )  # fmt: skip
    await record_payment(
        session, tenant_id, plan_code=bought["plan_code"], billing_period=bought["billing_period"], amount=rest, paid_at=paid_at,
        reference=payment_id, provider="razorpay", setup_fee_amount=bought["setup"], prepaid=True, note="Paid online from a client link",
    )  # fmt: skip
    for key, number in bought.get("extras", {}).items():  # paid with the first period: they start with it, on the day the store goes live
        await extras.add(session, tenant_id, key, number, paid_until=None, paid=0)
    if bought["level_price"] or bought["level"] != "default":
        await give(session, tenant_id, "template", detail=bought["level"], price=bought["level_price"])
    if bought["own_domain"]:
        await give(session, tenant_id, "own_domain", price=bought["domain_price"])
    if "custom" in bought:
        setup.build_price, setup.balance_due_first = bought["custom"]["setup"], True
        setup.setup_deadline = paid_at.astimezone(IST).date() + timedelta(days=bought["custom"]["days"])

    session.add(StoreApplication(
        tenant_id=tenant_id, status=SUBMITTED, answers=link.answers, submitted_at=paid_at, billing_period=bought["billing_period"],
        plan_code=bought["plan_code"] if bought["plan_code"] in ("BASIC", "PRO") else None,
    ))  # fmt: skip
    link.paid_at, link.tenant_id = paid_at, tenant_id
    if new:
        await password_reset.invite(session, account, link.shop_name, intro=f"Thank you. {link.shop_name} is registered with Ecommee and we have started on your store.")  # fmt: skip
    found = f"Found by {link.found_by_name}. Commission to be decided." if link.found_by != ME else "Found by you."
    await notify(
        session, NOTE_NEW_CLIENT, tenant_id, f"{link.shop_name} has paid: ready to build",
        f"{link.client_name} (+{link.whatsapp}) paid ₹{row.amount / 100:,.0f}. {found} The store should be live by {setup.setup_deadline:%d %b %Y}.",
        key=f"new-client:{link.id}",
    )  # fmt: skip
    await session.flush()
    return tenant_id


def snapshot(quote, custom: CustomRequest | None) -> dict:
    """What an order is for, at the prices on the review page."""
    out = {k: getattr(quote, k) for k in ("plan_code", "billing_period", "level", "own_domain", "setup", "first", "level_price", "domain_price", "extras")}
    if custom is not None:
        out["custom"] = {
            "request": str(custom.id), "setup": custom.setup_price, "monthly": custom.monthly_price, "yearly": custom.yearly_price,
            "days": custom.days, "included": custom.included,
        }  # fmt: skip
    return out


HANDLER = Handler(_settled, _apply)
