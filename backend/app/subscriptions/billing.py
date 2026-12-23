"""Brands pay for their plan with Razorpay Subscriptions (the platform's account).

Every brand starts on Basic with nothing paid (service.never_paid). Flow: the
console asks for a checkout (a Razorpay subscription is created; if the trial
is still running, its first charge is at the trial's end) → the owner
authorises it in Razorpay Checkout → the signed result is verified here and
the plan switches → Razorpay webhooks keep the status right from then on
(renewals, failed charges, cancellation). Plan prices are final; Razorpay
charges price + the platform's plan tax setting (0% by default). Brands' own Razorpay accounts are never
used. A subscription that ends leaves the brand paused (CANCELLED), not deleted.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.error_codes import BillingErrorCode, PaymentErrorCode
from app.core.exceptions import (
    AuthenticationError,
    ConflictError,
    ServiceUnavailableError,
    ValidationError,
)
from app.payments import razorpay
from app.subscriptions import extras
from app.subscriptions.constants import CUSTOM_PLAN, SubscriptionStatus
from app.subscriptions.models import BillingWebhookEvent, BrandSubscription, SubscriptionPlan
from app.subscriptions.service import (
    SubscriptionService,
    grant_allowance,
    in_setup,
    lapsed,
    never_paid,
    plan_by_code,
    with_plan_tax,
)
from app.tenants.models import Tenant

logger = logging.getLogger(__name__)

UNAVAILABLE = "Online billing is not set up yet. Contact the platform team to change plans."
TOTAL_CYCLES = 120  # ten years of monthly renewals; Razorpay requires a count


def _creds() -> razorpay.Credentials:
    creds = razorpay.env_credentials()
    if creds is None:
        raise ServiceUnavailableError(UNAVAILABLE, error_code=PaymentErrorCode.GATEWAY_UNAVAILABLE)
    return creds


async def _call(method: str, path: str, body: dict | None = None) -> dict[str, Any]:
    creds = _creds()
    try:
        async with httpx.AsyncClient(timeout=creds.timeout_seconds) as client:
            response = await client.request(
                method, f"{creds.api_url}{path}", json=body, auth=(creds.key_id, creds.key_secret)
            )
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ServiceUnavailableError(
            "Could not reach Razorpay. Try again shortly.", error_code=PaymentErrorCode.GATEWAY_UNAVAILABLE
        ) from exc
    if response.status_code != 200 or not isinstance(payload, dict):
        description = payload.get("error", {}).get("description") if isinstance(payload, dict) else None
        logger.warning("razorpay billing %s %s -> %s %s", method, path.split("/")[1], response.status_code, description)
        raise ServiceUnavailableError(
            "Razorpay could not set up the subscription. Try again shortly.",
            error_code=PaymentErrorCode.GATEWAY_UNAVAILABLE,
        )
    return payload


async def refund_payment(payment_id: str, amount: int, notes: dict[str, str]) -> str:
    """Refund part of a plan charge on the platform's Razorpay account; returns the refund id.

    Safe to retry: a refund carrying the same notes["key"] is found and reused.
    """
    existing = await _call("GET", f"/payments/{payment_id}/refunds")
    for item in existing.get("items") or []:
        if (item.get("notes") or {}).get("key") == notes["key"]:
            return str(item["id"])
    created = await _call("POST", f"/payments/{payment_id}/refund", {"amount": amount, "notes": notes})
    return str(created["id"])


async def ensure_razorpay_plan(session: AsyncSession, plan: SubscriptionPlan, billing_period: str = "monthly") -> str:
    """The Razorpay plan for this plan's list price per period (created on first use)."""
    yearly = billing_period == "yearly"
    existing = plan.razorpay_yearly_plan_id if yearly else plan.razorpay_plan_id
    if existing:
        return existing
    price = plan.yearly_price if yearly else plan.monthly_price
    _, amount = await with_plan_tax(session, price)
    created = await _call(
        "POST",
        "/plans",
        {
            "period": "yearly" if yearly else "monthly",
            "interval": 1,
            "item": {"name": f"Ecommee {plan.name} ({billing_period})", "amount": amount, "currency": plan.currency},
            "notes": {"plan_code": plan.code, "billing_period": billing_period, "price_before_tax": str(price)},
        },
    )
    if yearly:
        plan.razorpay_yearly_plan_id = str(created["id"])
    else:
        plan.razorpay_plan_id = str(created["id"])
    await session.commit()
    return str(created["id"])


async def priced_plan(session: AsyncSession, tenant: Tenant, plan: SubscriptionPlan, billing_period: str, price: int) -> str:
    """The Razorpay plan that charges `price` (before tax) each period: the list plan, or one made for this brand."""
    listed = plan.yearly_price if billing_period == "yearly" else plan.monthly_price
    if plan.code != CUSTOM_PLAN and price == listed:
        return await ensure_razorpay_plan(session, plan, billing_period)
    return await _own_razorpay_plan(session, tenant, plan, billing_period, price)


async def _own_razorpay_plan(session: AsyncSession, tenant: Tenant, plan: SubscriptionPlan, billing_period: str, price: int) -> str:
    """A Razorpay plan at this brand's own price: Custom, or a plan with extras.

    Made fresh for each checkout and never stored on the shared plan row:
    every such brand has its own price, and a changed quote must be charged
    on the next checkout.
    """
    if price <= 0:
        raise ValidationError("This brand's price is not set.", error_code=BillingErrorCode.PLAN_NOT_FOUND)
    _, amount = await with_plan_tax(session, price)
    created = await _call(
        "POST",
        "/plans",
        {
            "period": "yearly" if billing_period == "yearly" else "monthly",
            "interval": 1,
            "item": {"name": f"Ecommee {tenant.name} ({billing_period})", "amount": amount, "currency": plan.currency},
            "notes": {
                "plan_code": plan.code,
                "tenant_id": str(tenant.id),
                "billing_period": billing_period,
                "price_before_tax": str(price),
            },
        },
    )
    return str(created["id"])


# Stages where the client has not seen the finished store yet: nothing can be paid.
_SETUP_STAGES_CLOSED = ("REGISTERED", "SETUP_FEE_PAID", "IN_SETUP")
IN_SETUP_MESSAGE = (
    "Your store is being set up. You'll pay the first month after you've reviewed it."
)
PREPAID_MESSAGE = "Your store is being set up. Your first month is already paid and starts when your store goes live."
# A period paid by hand (or at sign-up) can be renewed from this long before it ends; the
# charge itself is always taken at the period's end, never earlier.
PAYMENT_OPENS_BEFORE = timedelta(days=3)


def paid_period_running(subscription: BrandSubscription | None, now: datetime | None = None) -> bool:
    """A period paid for, not by Razorpay autopay, that has not ended yet."""
    now = now or datetime.now(timezone.utc)
    return (
        subscription is not None
        and subscription.status == SubscriptionStatus.ACTIVE.value
        and subscription.billing_provider == "offline"  # paid by recorded payments (a plan set by the team is "manual")
        and subscription.current_period_end > now
    )


def payment_opens_at(subscription: BrandSubscription | None) -> datetime | None:
    """When the next payment for the current plan may be made (None: it may be made now)."""
    if not paid_period_running(subscription):
        return None
    opens = subscription.current_period_end - PAYMENT_OPENS_BEFORE
    return opens if opens > datetime.now(timezone.utc) else None


async def checkout_open(
    session: AsyncSession, tenant_id: uuid.UUID, subscription: BrandSubscription | None = None
) -> bool:
    """Whether the brand may start a checkout (a plan or a pack).

    Closed while the team is building the store (in setup, before the client's
    review): the first month is paid after the review. Opens when the team
    moves the store to Review.
    """
    from app.lifecycle.models import StoreSetup
    from app.subscriptions.service import in_setup

    if subscription is None:
        subscription = await session.scalar(
            select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id)
        )
    from app.subscriptions.payments import prepaid_payment

    # A period paid before go-live (sign-up, or by hand during setup): nothing more to pay until it has started.
    if await prepaid_payment(session, tenant_id) is not None:
        return False
    if not in_setup(subscription):
        return True
    stage = await session.scalar(select(StoreSetup.stage).where(StoreSetup.tenant_id == tenant_id))
    return stage is not None and stage not in _SETUP_STAGES_CLOSED


async def require_checkout_open(
    session: AsyncSession, tenant_id: uuid.UUID, subscription: BrandSubscription | None = None
) -> None:
    if not await checkout_open(session, tenant_id, subscription):
        from app.subscriptions.payments import prepaid_payment

        message = PREPAID_MESSAGE if await prepaid_payment(session, tenant_id) is not None else IN_SETUP_MESSAGE
        raise ValidationError(message, error_code=BillingErrorCode.STORE_IN_SETUP)


async def start_checkout(
    session: AsyncSession, tenant: Tenant, plan_code: str, billing_period: str = "monthly"
) -> dict[str, Any]:
    """Create the Razorpay subscription the owner will authorise in Checkout.

    The brand pays the plan's list price. The first charge also carries the
    one-time setup fee (a Razorpay add-on) unless it was already paid.
    """
    from app.subscriptions.payments import quote

    plan = await plan_by_code(session, plan_code)
    custom = plan.code == CUSTOM_PLAN
    if not plan.is_active or (not custom and (not plan.is_public or plan.monthly_price <= 0)):
        raise ValidationError("Choose one of the listed plans.", error_code=BillingErrorCode.PLAN_NOT_FOUND)
    if billing_period not in ("monthly", "yearly"):
        raise ValidationError("Choose monthly or yearly billing.")
    subscription = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant.id))
    if subscription is None:
        raise ConflictError("This brand has no subscription record.")
    await require_checkout_open(session, tenant.id, subscription)
    opens = payment_opens_at(subscription)
    if subscription.plan_id == plan.id and opens is not None:
        # Already paid for this period: no second charge for it, from the console or the API.
        raise ValidationError(
            f"Your plan is paid until {subscription.current_period_end:%d %b %Y}. "
            f"The next payment opens on {opens:%d %b %Y}.",
            error_code=BillingErrorCode.PAYMENT_NOT_DUE,
        )
    if custom and subscription.plan_id != plan.id:
        # A Custom price is quoted per brand by the platform team; only a brand put on it pays it.
        raise ValidationError("Choose one of the listed plans.", error_code=BillingErrorCode.PLAN_NOT_FOUND)
    if (
        subscription.plan_id == plan.id
        and subscription.billing_provider == "razorpay"
        and subscription.status in (SubscriptionStatus.ACTIVE.value, SubscriptionStatus.TRIALING.value)
    ):
        raise ConflictError(f"You are already on the {plan.name} plan.")
    # Nothing paid yet: choosing Pro instead of Basic is a first choice, not an upgrade to work out by hand.
    if subscription.plan_id != plan.id and not never_paid(subscription):
        current = await session.get(SubscriptionPlan, subscription.plan_id)
        to_pro = current is not None and current.code == "BASIC" and plan.code == "PRO"
        running = subscription.status == SubscriptionStatus.ACTIVE.value and subscription.current_period_end > datetime.now(timezone.utc)
        if to_pro and running and get_settings().merchant_self_upgrade:
            raise ValidationError("Choose Move to Pro in Plan & billing: your unused days are taken off.")
        if to_pro and not get_settings().merchant_self_upgrade:
            # A Basic store (paid, on trial or after its review) moves to Pro through the
            # team for now (days already paid and the setup-fee difference are worked out by hand).
            raise ValidationError("To move to Pro, message us on WhatsApp and we'll switch your plan.")

    from app.onboarding.rules import under_review
    from app.subscriptions.payments import note_not_open_yet, waits_for_go_live

    if never_paid(subscription):
        await note_not_open_yet(session, tenant.id)

    if await waits_for_go_live(session, tenant.id) and (
        in_setup(subscription) or never_paid(subscription) or await under_review(session, tenant.id)
    ):
        # Not open yet: a one-time payment for the first period, which starts at go-live. A Razorpay
        # subscription would date every later charge from today instead of from the live date;
        # automatic payments are set up near the end of the first period, charging on its last day.
        from app.subscriptions import setup_fee

        return await setup_fee.start_checkout(session, tenant, plan.code, billing_period, before_go_live=True)

    from app.subscriptions import autopay

    await autopay.release_failed(session, tenant.id)  # never a second one while Razorpay may still charge the first

    due = await quote(session, tenant.id, plan.code, billing_period)
    razorpay_plan_id = await priced_plan(session, tenant, plan, billing_period, due.subscription_amount)
    held = await session.get(SubscriptionPlan, subscription.plan_id)
    wanted = await extras.next_period(session, tenant.id, from_plan=held.code if held else None, plan_code=plan.code)
    now = datetime.now(timezone.utc)
    # Paying charges straight away: there is no free trial. The one exception is a store that has
    # authorised a Razorpay subscription not charged yet (changing plan): its first charge date stays.
    trial_end = (
        subscription.current_period_end
        if subscription.status == SubscriptionStatus.TRIALING.value
        and subscription.current_period_end > now
        and not in_setup(subscription)
        and not never_paid(subscription)
        and not await under_review(session, tenant.id)
        else None
    )
    if subscription.plan_id == plan.id and paid_period_running(subscription, now):
        # Renewing a period already paid for: the first charge waits for its end.
        trial_end = subscription.current_period_end
    body: dict[str, Any] = {
        "plan_id": razorpay_plan_id,
        "total_count": TOTAL_CYCLES,
        "quantity": 1,
        "customer_notify": 1,
        "notes": {"tenant_id": str(tenant.id), "plan_code": plan.code, "billing_period": billing_period},
    }
    _, recurring = await with_plan_tax(session, due.subscription_amount)
    if due.setup_fee:
        _, setup_with_tax = await with_plan_tax(session, due.setup_fee)
        name = "Setup fee difference" if subscription.setup_fee_paid_at else "One-time setup fee"
        body["addons"] = [{"item": {"name": name, "amount": setup_with_tax, "currency": plan.currency}}]
    if trial_end is not None:
        body["start_at"] = int(trial_end.timestamp())
    # The unpaid one from an earlier click is used again; any other unpaid one is cancelled first.
    created = await autopay.unpaid_offer(
        session, tenant.id, razorpay_plan_id=razorpay_plan_id, start_at=body.get("start_at"), first_charge=due.total
    )
    if created is None:
        created = await _call("POST", "/subscriptions", body)
    subscription.pending_plan_id = plan.id
    # The new subscription replaces the stored id only once it is authorised.
    pending_id = str(created["id"])
    await autopay.remember(  # matched later even if the browser closes
        session, tenant.id, plan.code, billing_period, pending_id, razorpay_plan_id=razorpay_plan_id, first_charge=due.total,
        change={"extras": wanted} if wanted else None,
    )
    await session.commit()
    return {
        "subscription_id": pending_id,
        "key_id": _creds().key_id,
        "plan_code": plan.code,
        "plan_name": plan.name,
        # The plan's price per period (what every renewal charges)...
        "amount": recurring,
        "amount_before_tax": due.subscription_amount,
        # ...and the first charge, which also carries the one-time setup fee unless already paid.
        "setup_fee": due.setup_fee,
        "first_charge": due.total,
        "billing_period": billing_period,
        "currency": plan.currency,
        "trial_days": max(0, (trial_end - now).days) if trial_end else 0,
        "first_charge_at": trial_end,
        "short_url": created.get("short_url"),
    }


def _signature_ok(payment_id: str, subscription_id: str, signature: str) -> bool:
    expected = hmac.new(_creds().key_secret.encode(), f"{payment_id}|{subscription_id}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


async def confirm_checkout(
    session: AsyncSession, tenant_id: uuid.UUID, *, payment_id: str, subscription_id: str, signature: str
) -> BrandSubscription:
    if not _signature_ok(payment_id, subscription_id, signature):
        raise ValidationError("The payment could not be verified.", error_code=PaymentErrorCode.INVALID_SIGNATURE)
    remote = await _call("GET", f"/subscriptions/{subscription_id}")
    if (remote.get("notes") or {}).get("tenant_id") != str(tenant_id):
        raise ValidationError("This subscription belongs to another brand.", error_code=PaymentErrorCode.VERIFICATION_FAILED)
    from app.subscriptions import autopay

    row, problem = await autopay.find(session, subscription_id, autopay.notes_of(remote))
    if row is None:
        raise ValidationError(f"The payment could not be verified: {problem}.", error_code=PaymentErrorCode.VERIFICATION_FAILED)
    linked = await autopay.link(session, row, start_at=remote.get("start_at"), via="confirm")
    await session.commit()
    await autopay.stop(linked.cancel, tenant_id)  # a plan this one replaces, or a second payment for the same plan
    if linked.state == autopay.DUPLICATE:
        await autopay.fetch_pay_now(session, row)
        raise ConflictError(autopay.DUPLICATE_MESSAGE, error_code=BillingErrorCode.DUPLICATE_PAYMENT)
    await autopay.fetch_pay_now(session, row)
    return linked.subscription


async def _not_charged_yet(subscription_id: str) -> bool:
    remote = await _call("GET", f"/subscriptions/{subscription_id}")
    return str(remote.get("status") or "").lower() == "authenticated"


async def cancel(session: AsyncSession, tenant_id: uuid.UUID) -> BrandSubscription:
    """Stop renewing; the paid plan lasts until the end of the period already paid.

    Plans paid by hand (payment links, recorded payments) are cancelled here
    too: the store stays open until the period ends, then closes; reminders stop.
    """
    from app.notifications import client_notices

    subscription = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id))
    if subscription is None or lapsed(subscription):
        raise ConflictError("There is no plan to cancel.")
    if subscription.billing_provider != "razorpay":
        if never_paid(subscription):
            raise ConflictError("Nothing has been paid yet, so there is nothing to cancel.")
        if in_setup(subscription):
            raise ConflictError("Your store is still being built. Message us on WhatsApp if you don't want to go ahead.")
        if subscription.billing_exempt:
            raise ConflictError("This store is not billed.")
        if not subscription.cancel_at_period_end:
            subscription.cancel_at_period_end = True
            await client_notices.plan_cancelled(session, subscription)
        await session.commit()
        return subscription
    if not subscription.external_subscription_id:
        raise ConflictError("There is no paid subscription to cancel.")
    if subscription.status == SubscriptionStatus.TRIALING.value:
        # Nothing has been charged yet: drop the mandate; the store is unpaid again.
        await _call("POST", f"/subscriptions/{subscription.external_subscription_id}/cancel", {"cancel_at_cycle_end": 0})
        subscription.billing_provider = "manual"
        subscription.external_subscription_id = None
        subscription.provider_event_at = None
        subscription.cancel_at_period_end = False
    elif subscription.current_period_end > datetime.now(timezone.utc) and await _not_charged_yet(subscription.external_subscription_id):
        # Approved, with its first charge at the end of the period already paid: there is no cycle to
        # end, so it is stopped now and the store stays open for the time it has paid for.
        old = subscription.external_subscription_id
        subscription.billing_provider = "offline"  # let go of it first: its "cancelled" message must not close the store
        subscription.external_subscription_id = subscription.provider_event_at = None
        subscription.cancel_at_period_end = True
        await session.flush()
        await _call("POST", f"/subscriptions/{old}/cancel", {"cancel_at_cycle_end": 0})
        await client_notices.plan_cancelled(session, subscription)
    else:
        await _call("POST", f"/subscriptions/{subscription.external_subscription_id}/cancel", {"cancel_at_cycle_end": 1})
        if not subscription.cancel_at_period_end:
            subscription.cancel_at_period_end = True
            await client_notices.plan_cancelled(session, subscription)
    await session.commit()
    return subscription


async def resume(session: AsyncSession, tenant_id: uuid.UUID) -> BrandSubscription:
    """Undo a cancel on a plan paid by hand, before its period ends.

    A Razorpay subscription can't be restarted once cancelled: the merchant pays
    again instead, which starts a new one.
    """
    subscription = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id))
    if subscription is None or not subscription.cancel_at_period_end or lapsed(subscription):
        raise ConflictError("There is no cancelled plan to keep.")
    if subscription.billing_provider == "razorpay":
        raise ConflictError("Pay again from Plan & billing to keep your plan.")
    subscription.cancel_at_period_end = False
    await session.commit()
    return subscription


async def _downgrade(session: AsyncSession, subscription: BrandSubscription) -> None:
    """The paid subscription ended: the brand is paused on its plan until it pays again."""
    now = datetime.now(timezone.utc)
    if subscription.never_auto_pause and not subscription.cancel_at_period_end:
        # Razorpay ended it (the owner did not cancel) and this store never pauses by itself:
        # it stays open, owing its payment, and the team is told (missed_payment_notices).
        subscription.status = SubscriptionStatus.PAST_DUE.value
        subscription.past_due_since = subscription.past_due_since or now
        subscription.billing_provider = "offline"
        subscription.external_subscription_id = None
        subscription.provider_event_at = None
        return
    subscription.status = SubscriptionStatus.CANCELLED.value
    subscription.billing_provider = "manual"
    subscription.external_subscription_id = None
    subscription.provider_event_at = None
    subscription.cancel_at_period_end = False
    subscription.past_due_since = subscription.autopay_halted_at = None
    if subscription.current_period_end > now:
        # Ended early (e.g. cancelled by Razorpay): pause from now.
        subscription.current_period_end = max(now, subscription.current_period_start + timedelta(seconds=1))


def webhook_signature_ok(raw_body: bytes, signature: str | None) -> bool:
    settings = get_settings()
    secret = settings.razorpay_billing_webhook_secret or settings.razorpay_webhook_secret
    if not secret:
        raise ServiceUnavailableError("Billing webhooks are not configured")
    if not signature:
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


# Razorpay's own state of the subscription, as carried in the event payload.
_TERMINAL_REMOTE_STATES = frozenset({"cancelled", "completed", "expired"})
_ACTIVATING = ("subscription.activated", "subscription.charged", "subscription.resumed")
_PAST_DUE = ("subscription.pending", "subscription.halted")
_ENDING = ("subscription.cancelled", "subscription.completed")


async def _payment_purpose(session: AsyncSession, payment: dict[str, Any], order: dict[str, Any]) -> str | None:
    """What a captured payment on the platform account paid for, without trusting Razorpay to copy notes.

    Our own order tables first (sign-up and pack orders), then the payment's
    notes, then the order's notes (from the event, or fetched from Razorpay).
    """
    from app.charges import service as charges
    from app.subscriptions import setup_fee
    from app.subscriptions.models import PackOrder

    order_id = str(payment.get("order_id") or "")
    if order_id:
        if await setup_fee.is_signup_order(session, order_id):
            return setup_fee.PURPOSE
        if await charges.is_order(session, order_id):
            return "charge"
        if await session.scalar(select(PackOrder.id).where(PackOrder.razorpay_order_id == order_id)) is not None:
            return "credit_pack"
    notes = payment.get("notes") if isinstance(payment.get("notes"), dict) else {}
    if notes.get("purpose"):
        return str(notes["purpose"])
    if not order_id:
        return None
    if str(order.get("id") or "") != order_id:
        order = await _call("GET", f"/orders/{order_id}")  # unreachable: 503, so Razorpay retries
    order_notes = order.get("notes") if isinstance(order.get("notes"), dict) else {}
    return str(order_notes["purpose"]) if order_notes.get("purpose") else None


async def handle_webhook(
    session: AsyncSession, raw_body: bytes, signature: str | None, event_id: str | None = None
) -> str:
    """Apply one signed subscription event; returns applied/ignored/rejected/duplicate.

    State policy (F13): an event is applied only if it is newer than the last
    event applied to that subscription (Razorpay's ``created_at``), belongs to
    the same brand, and — for activating events — Razorpay itself does not
    already report the subscription as ended. A cancelled subscription's id is
    cleared, so any later event for it is ignored. Each event id is recorded
    once, which makes retries no-ops; the outcome and reason are kept.
    """
    if not webhook_signature_ok(raw_body, signature):
        raise AuthenticationError("Invalid webhook signature", error_code=PaymentErrorCode.INVALID_SIGNATURE)
    try:
        event = json.loads(raw_body)
    except ValueError as exc:
        raise ValidationError("Webhook body is not JSON") from exc
    if not isinstance(event, dict):
        raise ValidationError("Webhook body is not a JSON object")
    name = str(event.get("event", ""))[:60]
    payment = ((event.get("payload") or {}).get("payment") or {}).get("entity") or {}
    purpose = None
    if name in ("payment.captured", "order.paid"):
        order_entity = ((event.get("payload") or {}).get("order") or {}).get("entity") or {}
        purpose = await _payment_purpose(session, payment, order_entity)
    is_pack = purpose == "credit_pack"
    is_setup_fee = purpose in ("signup", "setup_fee")  # sign-up payment (setup_fee.PURPOSES)
    is_charge = purpose == "charge"  # a one-time payment (app.charges)
    if is_setup_fee or is_charge:
        is_pack = True  # recorded per order, like a pack (handled below)
    if not name.startswith("subscription.") and not is_pack:
        return "ignored"
    entity = ((event.get("payload") or {}).get("subscription") or {}).get("entity") or {}
    external_id = str(entity["id"])[:200] if entity.get("id") else None
    if is_pack:
        external_id = str(payment.get("order_id") or "")[:200] or None
    created = event.get("created_at")
    event_at = datetime.fromtimestamp(int(created), timezone.utc) if isinstance(created, (int, float)) else None
    # Razorpay sends X-Razorpay-Event-Id; a retry repeats it. Without it, the
    # signed body itself identifies the delivery.
    provider_event_id = (event_id or "").strip()[:100] or "sha256:" + hashlib.sha256(raw_body).hexdigest()

    recorded = await session.execute(
        insert(BillingWebhookEvent)
        .values(
            id=uuid.uuid4(), provider_event_id=provider_event_id, event=name,
            external_subscription_id=external_id, event_created_at=event_at, outcome="pending",
        )
        .on_conflict_do_nothing(constraint="uq_billing_webhook_events_provider_event_id")
        .returning(BillingWebhookEvent.id)
    )  # fmt: skip
    row_id = recorded.scalar_one_or_none()
    if row_id is None:
        await session.rollback()
        logger.info("billing webhook duplicate", extra={"event": name, "provider_event_id": provider_event_id})
        return "duplicate"

    async def finish(outcome: str, reason: str | None = None, tenant_id: uuid.UUID | None = None) -> str:
        await session.execute(
            update(BillingWebhookEvent)
            .where(BillingWebhookEvent.id == row_id)
            .values(outcome=outcome, reason=reason, tenant_id=tenant_id)
        )
        await session.commit()
        if outcome == "rejected":
            logger.warning(
                "billing webhook rejected",
                extra={"event": name, "reason": reason, "subscription": external_id, "tenant_id": str(tenant_id)},
            )
        return outcome

    if is_setup_fee:
        from app.subscriptions import setup_fee

        outcome, reason, fee_tenant = await setup_fee.apply_webhook_payment(session, payment)
        if outcome == "duplicate":
            outcome, reason = "ignored", "setup fee already recorded for this payment"
        if outcome == "rejected":
            from app.subscriptions.autopay import tell_unmatched

            await tell_unmatched(session, f"order {external_id}", payment, str(reason))
        return await finish(outcome, reason, fee_tenant)
    if is_charge:
        from app.charges import service as charges
        from app.subscriptions.autopay import tell_unmatched

        outcome, reason, owner = await charges.process(session, str(external_id), payment, via="webhook")
        if outcome == "duplicate":
            outcome, reason = "ignored", "already recorded for this payment"
        elif outcome == "duplicate_payment":
            outcome = "applied"
        elif outcome == "rejected":
            await tell_unmatched(session, f"order {external_id}", payment, str(reason))
        return await finish(outcome, reason, owner)
    if is_pack:
        from app.subscriptions.packs import apply_webhook_payment

        outcome, reason, pack_tenant = await apply_webhook_payment(session, payment)
        if outcome == "duplicate":
            outcome, reason = "ignored", "pack already credited for this payment"
        return await finish(outcome, reason, pack_tenant)
    if not external_id:
        return await finish("ignored", "no subscription id")
    from app.subscriptions import autopay

    payment = ((event.get("payload") or {}).get("payment") or {}).get("entity") or {}
    paid = autopay.money(name, payment)
    remote_status = str(entity.get("status") or "").lower()
    ended = name in _ACTIVATING and remote_status in _TERMINAL_REMOTE_STATES

    def ts(key: str) -> datetime | None:
        value = entity.get(key)
        return datetime.fromtimestamp(int(value), timezone.utc) if value else None

    async def record(tenant: uuid.UUID, plan_code: str, period: str) -> None:
        await autopay.record_charge(
            session, tenant_id=tenant, plan_code=plan_code, billing_period=period, payment=payment,
            start=ts("current_start"), end=ts("current_end"), paid_at=event_at or datetime.now(timezone.utc), subscription_id=external_id,
        )  # fmt: skip

    replaced: str | None = None
    subscription = await session.scalar(
        select(BrandSubscription).where(BrandSubscription.external_subscription_id == external_id).with_for_update()
    )
    if subscription is None:
        # Not confirmed by the browser, replaced by a plan switch, already ended, or another app's.
        row, problem = await autopay.find(session, external_id, autopay.notes_of(entity))
        if row is None:
            if problem and paid:
                await autopay.tell_unmatched(session, external_id, payment, problem)
                return await finish("rejected", f"cannot be matched: {problem}")
            return await finish("ignored", "unknown, replaced or ended subscription")
        waits = ts("start_at")
        authorised = name in _ACTIVATING or (
            name == "subscription.authenticated" and waits is not None and waits > datetime.now(timezone.utc)
        )  # authorised to be charged now: wait for the charge itself
        if not authorised:
            if remote_status in _TERMINAL_REMOTE_STATES and row.status == autopay.OPEN:
                row.status = autopay.CLOSED
            return await finish("ignored", "not paid, replaced or ended subscription", row.tenant_id)
        if ended:
            if not paid:
                return await finish("rejected", f"activation for a subscription Razorpay reports as {remote_status}", row.tenant_id)
            await record(row.tenant_id, row.plan_code, row.billing_period)
            await autopay.tell_ended(session, row, payment)
            return await finish("applied", "payment recorded; the subscription had ended", row.tenant_id)
        linked = await autopay.link(session, row, start_at=entity.get("start_at"), via="webhook")
        if linked.state == autopay.DUPLICATE:
            if paid:
                await autopay.tell_duplicate(session, row, payment)
            outcome = await finish("applied" if paid else "ignored", "second automatic payment: stopped, for refund", row.tenant_id)
            await autopay.stop(linked.cancel, linked.subscription.tenant_id)
            await autopay.fetch_pay_now(session, row)
            return outcome
        if linked.state == autopay.ENDED:
            if not paid:
                return await finish("ignored", "replaced or ended subscription", row.tenant_id)
            await record(row.tenant_id, row.plan_code, row.billing_period)
            await autopay.tell_ended(session, row, payment)
            return await finish("applied", "payment recorded; the subscription had ended", row.tenant_id)
        subscription, replaced = linked.subscription, linked.cancel
        if name not in _ACTIVATING:  # authorised, first charge on a later date
            subscription.provider_event_at = event_at
            owner = subscription.tenant_id
            outcome = await finish("applied", None, owner)
            await autopay.stop(replaced, owner)
            await autopay.fetch_pay_now(session, row)
            return outcome
    tenant_id = subscription.tenant_id

    noted_tenant = autopay.notes_of(entity).get("tenant_id")
    if noted_tenant is not None and str(noted_tenant) != str(tenant_id):
        if paid:
            await autopay.tell_unmatched(session, external_id, payment, "its notes name another store")
        return await finish("rejected", "subscription notes name another brand", tenant_id)
    if name not in _ACTIVATING + _PAST_DUE + _ENDING:
        return await finish("ignored", "event not handled", tenant_id)
    plan = await session.get(SubscriptionPlan, subscription.plan_id)
    if event_at is not None and subscription.provider_event_at is not None and event_at < subscription.provider_event_at:
        if paid:  # an older charge arriving late: the money counts, the newer state stays
            await record(tenant_id, plan.code, subscription.billing_period)
            return await finish("applied", "payment recorded; a newer event already set the state", tenant_id)
        return await finish("rejected", "stale: older than the last applied event", tenant_id)
    if ended:
        if paid:
            await record(tenant_id, plan.code, subscription.billing_period)
            return await finish("applied", f"payment recorded; Razorpay reports the subscription as {remote_status}", tenant_id)
        return await finish("rejected", f"activation for a subscription Razorpay reports as {remote_status}", tenant_id)

    if name in _ACTIVATING:
        subscription.status = SubscriptionStatus.ACTIVE.value
        subscription.past_due_since = subscription.autopay_halted_at = None
        start, end = ts("current_start"), ts("current_end")
        checkout, _ = await autopay.covers(session, external_id)
        waiting = autopay.not_started(checkout, start, event_at)  # a change just approved: the period already paid for stays
        if start and end and end > start and not waiting:
            subscription.current_period_start, subscription.current_period_end = start, end
        await session.flush()
        if paid:
            await autopay.record_charge(
                session, tenant_id=tenant_id, plan_code=plan.code, billing_period=subscription.billing_period, payment=payment,
                start=subscription.current_period_start, end=subscription.current_period_end, paid_at=event_at or datetime.now(timezone.utc),
                subscription_id=external_id,
            )  # fmt: skip
        # Unique per plan and period: a retried charge grants nothing twice.
        await grant_allowance(session, tenant_id, plan, subscription.current_period_start)
    elif name in _PAST_DUE:
        if subscription.status != SubscriptionStatus.PAST_DUE.value:
            subscription.status = SubscriptionStatus.PAST_DUE.value
            subscription.past_due_since = datetime.now(timezone.utc)
        # Halted: Razorpay has stopped retrying. Pending: it is still trying, so nothing else may be paid.
        subscription.autopay_halted_at = datetime.now(timezone.utc) if name == "subscription.halted" else None
    else:
        await _downgrade(session, subscription)
    if event_at is not None:
        subscription.provider_event_at = event_at
    outcome = await finish("applied", None, tenant_id)
    await autopay.stop(replaced, tenant_id)
    return outcome


async def overview(session: AsyncSession, tenant_id: uuid.UUID) -> dict[str, Any]:
    from app.subscriptions.entitlements import public_plans

    service = SubscriptionService(session, tenant_id)
    current = await service.current()
    subscription, plan = current if current else (None, None)
    return {
        "subscription": subscription,
        "plan": plan,
        "plans": await public_plans(session),
        "online_billing": razorpay.env_credentials() is not None,
    }
