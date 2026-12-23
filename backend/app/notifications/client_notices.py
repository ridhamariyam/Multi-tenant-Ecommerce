"""Emails from Ecommee to a brand's owner about their account, money and sales.

Event emails are queued inside the caller's transaction:
  account_created   a merchant signs up
  payment_received  a plan payment is recorded (Razorpay or by the team)
  ready_for_review  the team moves a store to Review: check it, then pay the first month

The sweeps run from the scheduler and are safe to repeat (every email has a
dedupe key, so each goes out once):
  queue_new_order_alerts  one email per new sale (COD placed, or online paid)
  queue_account_notices   renewal due, payment overdue,
                          products used up, last month's order summary

All of them go to the owner's merchant email (platform_emails.owner_address).
"""

from __future__ import annotations

import logging
import math
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import and_, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.notifications import email
from app.notifications.models import EmailStatus, OutboxEmail
from app.notifications.platform_emails import owner_address, rupees

log = logging.getLogger(__name__)

NEW_ORDER_WINDOW = timedelta(days=1)  # older sales never get a "new order" email
RENEWAL_WARN_DAYS = 5
LATE_REMIND_DAYS = (0, 3, 6)  # days after the due date
UNREMINDED_DAYS = 3  # more days when a store is about to pause and no reminder has reached its owner
USAGE_THRESHOLDS = (80, 100)


def _console(path: str = "") -> str:
    return f"{get_settings().console_base_url}{path}"


def _money(amount: Decimal | int | None) -> str:
    return f"₹{Decimal(amount or 0):,.2f}".replace(".00", "")


async def _send(
    session: AsyncSession, *, kind: str, key: str, to: str, headline: str, paragraphs: list[str],
    button: tuple[str, str] | None, tenant_id: uuid.UUID | None,
) -> bool:  # fmt: skip
    return await email.enqueue(
        session, kind=kind, dedupe_key=key, to=to, subject=headline, text="\n\n".join([headline, *paragraphs]),
        html_body=email.ecommee_html(headline, paragraphs, button), tenant_id=tenant_id,
    )  # fmt: skip


# ---------------------------------------------------------------- events


async def account_created(session: AsyncSession, account) -> None:
    """Welcome email for a merchant who signed up. Caller commits."""
    name = (account.name or "").strip().split(" ")[0] or "there"
    await _send(
        session, kind="account-created", key=f"account-created:{account.id}", to=account.email,
        headline="Your Ecommee account is ready",
        paragraphs=[
            f"Hi {name}, welcome to Ecommee. Your account {account.email} has been created.",
            "Sign in to your console to set up your store, add products and start taking orders.",
        ],
        button=("Open your console", _console()), tenant_id=None,
    )  # fmt: skip


async def plan_cancelled(session: AsyncSession, sub) -> None:
    """The merchant cancelled their plan in the console: tell them and the team. Caller commits."""
    to, brand = await owner_address(session, sub.tenant_id)
    ends = f"{sub.current_period_end:%d %b %Y}"
    if to:
        await _send(
            session, kind="plan-cancelled", key=f"plan-cancelled:{sub.tenant_id}:{sub.current_period_end:%Y-%m-%d}", to=to,
            headline=f"{brand}'s plan is cancelled",
            paragraphs=[
                f"You cancelled your plan. {brand} stays open until {ends}; no more payments are due.",
                "After that your store closes: shoppers can't see it. Nothing is deleted, and you can pay again any time to reopen it.",
                "Changed your mind? Open Plan & billing and choose Keep my plan before that date.",
            ],
            button=("Open Plan & billing", _console("/billing")), tenant_id=sub.tenant_id,
        )  # fmt: skip
    team = (get_settings().email_from_address or "").strip()
    if team:
        await _send(
            session, kind="plan-cancelled-team", key=f"plan-cancelled-team:{sub.tenant_id}:{sub.current_period_end:%Y-%m-%d}",
            to=team, headline=f"Client cancelled: {brand}",
            paragraphs=[f"{brand} ({to or 'no owner email'}) cancelled their plan in the console. Their store stays open until {ends}, then closes."],
            button=None, tenant_id=sub.tenant_id,
        )  # fmt: skip


CHARGE_NAMES = {
    "setup_fee": "one-time setup fee", "domain_service": "connecting your own domain", "template": "template", "extra": "extra", "wallet": "WhatsApp message balance",
}  # fmt: skip


async def payment_received(session: AsyncSession, payment, plan_name: str | None = None) -> None:
    """Receipt email for a plan payment or a one-time charge (setup fee). Caller commits."""
    to, brand = await owner_address(session, payment.tenant_id)
    if not to:
        return
    total, together = payment.amount, ""
    if payment.kind == "plan":
        from app.subscriptions.models import PlanPayment
        from app.subscriptions.payments import prepaid_payment

        # One-time items paid in the same Razorpay payment (a client link's template or domain).
        others = (
            await session.scalars(select(PlanPayment).where(PlanPayment.tenant_id == payment.tenant_id, PlanPayment.reference.startswith(f"{payment.reference}:", autoescape=True)))
        ).all()
        total += sum(o.amount for o in others)
        together = "".join(f" {CHARGE_NAMES[o.kind].capitalize()}: {rupees(o.amount)}." for o in others)

        prepaid = await prepaid_payment(session, payment.tenant_id)
        if prepaid is not None and prepaid.id == payment.id:  # sign-up: the month starts at go-live
            setup = f"One-time setup fee: {rupees(payment.setup_fee_amount)}. " if payment.setup_fee_amount else ""
            first = "First year" if payment.billing_period == "yearly" else "First month"
            detail = (
                f"{setup}{first} of {plan_name}: {rupees(payment.subscription_amount)}, "
                "starting on the day your store goes live."
            )
        else:
            period = f"{payment.period_start:%d %b %Y} to {payment.period_end:%d %b %Y}"
            detail = f"Plan: {plan_name} ({payment.billing_period}), covering {period}."
            if payment.setup_fee_amount:
                detail += f" Includes the one-time setup fee of {rupees(payment.setup_fee_amount)}."
    else:
        detail = f"For: {CHARGE_NAMES.get(payment.kind, 'one-time charge')}."
    await _send(
        session, kind="payment-received", key=f"payment-received:{payment.id}", to=to,
        headline=f"Payment received for {brand}",
        paragraphs=[
            f"Thank you. We've received {rupees(total)} for {brand}.", detail + together,
            f"Receipt number: {payment.receipt_number}. You can download the receipt from Plan & billing.",
        ],
        button=("Open Plan & billing", _console("/billing")), tenant_id=payment.tenant_id,
    )  # fmt: skip


async def store_live(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    """The team made the store live. Sent once per store. Caller commits."""
    from app.stores.models import Store
    from app.stores.service import store_url

    to, brand = await owner_address(session, tenant_id)
    if not to:
        return
    store = await session.scalar(select(Store).where(Store.tenant_id == tenant_id))
    await _send(
        session, kind="application-live", key=f"application-live:{tenant_id}:live", to=to, headline=f"{brand} is live",
        paragraphs=[f"Good news: {brand} is live.", *([f"Your store: {store_url(store)}"] if store is not None else []),
                    "Sign in to your console to add more products and manage orders."],
        button=("Open your console", _console("/")), tenant_id=tenant_id,
    )  # fmt: skip


async def domain_expiring(session: AsyncSession, domain, store, key: str, now: datetime) -> bool:
    """The owner's own domain runs out: they renew it with their domain company. No payment link. Caller commits."""
    from app.stores.expiry import notice
    from app.stores.service import store_url

    to, brand = await owner_address(session, domain.tenant_id)
    said = notice(domain, store_url(store), now) if store is not None else None
    if not to or said is None:
        return False
    return await _send(
        session, kind="domain-expiry", key=key, to=to, headline=said[0],
        paragraphs=[f"This is the web address of {brand}.", said[1], "Already renewed? Then you can ignore this email."],
        button=None, tenant_id=domain.tenant_id,
    )  # fmt: skip


async def whatsapp_balance_low(session: AsyncSession, tenant_id: uuid.UUID, balance: int, key: str) -> None:
    """This month's messages are used up and the wallet is nearly empty. Caller commits."""
    to, brand = await owner_address(session, tenant_id)
    if to:
        await _send(
            session, kind="whatsapp-balance", key=key, to=to, headline=f"{brand}: your WhatsApp messages are running out",
            paragraphs=[f"This month's included messages are used up, and your wallet has {rupees(balance)} left.",
                        "When it's empty, WhatsApp messages stop until you add money or a new month starts. Your store keeps working as normal."],
            button=("Add money", f"{get_settings().console_base_url}/whatsapp"), tenant_id=tenant_id,
        )  # fmt: skip


async def daily_summary(
    session: AsyncSession, tenant_id: uuid.UUID, brand: str, day: str, orders: int, sales: str, low: list[tuple[str, int]], key: str
) -> bool:
    """The owner's day in numbers. Caller commits."""
    to, _ = await owner_address(session, tenant_id)
    if not to:
        return False
    lines = [f"Orders: {orders}", f"Sales: {sales}"]
    if low:
        more = f", and {len(low) - 10} more" if len(low) > 10 else ""
        lines.append("Running low: " + ", ".join(f"{name} ({max(left, 0)} left)" for name, left in low[:10]) + more)
    else:
        lines.append("Nothing is running low.")
    return await _send(session, kind="daily-summary", key=key, to=to, headline=f"{brand}: your summary for {day}", paragraphs=lines,
                       button=("Open your dashboard", get_settings().console_base_url), tenant_id=tenant_id)  # fmt: skip


async def payment_missed_team(session: AsyncSession, tenant_id: uuid.UUID, title: str, due: datetime) -> None:
    """To the team: a store that never pauses by itself has not paid. Caller commits."""
    team = (get_settings().email_from_address or "").strip()
    if team:
        await _send(
            session, kind="payment-missed-team", key=f"payment-missed-team:{tenant_id}:{due:%Y-%m-%d}", to=team, headline=title,
            paragraphs=["This store is set to never pause by itself, so it stays open.",
                        "Contact the client, or pause the store from its page in Super admin."],
            button=None, tenant_id=tenant_id,
        )  # fmt: skip


async def billing_alert_team(session: AsyncSession, tenant_id: uuid.UUID | None, key: str, title: str, body: str) -> None:
    """To the team: money received that needs a person. Caller commits."""
    team = (get_settings().email_from_address or "").strip()
    if team:
        await _send(
            session, kind="billing-alert-team", key=f"billing-alert-team:{key}", to=team, headline=title,
            paragraphs=[body], button=None, tenant_id=tenant_id,
        )  # fmt: skip


async def ready_for_review(session: AsyncSession, tenant_id: uuid.UUID, at: datetime) -> str | None:
    """The team moved the store to Review: how to sign in, then look it over and pay the first month.

    Carries the dashboard address, the login email and a one-time set-your-password
    link (7 days), never a password. Returns that link, so the team can also send it
    on WhatsApp, or None when no email is due. Caller commits.
    """
    from app.brands.models import BrandMember
    from app.merchants.models import MerchantAccount
    from app.notifications.password_reset import set_password_link
    from app.stores.models import Store
    from app.stores.service import store_url
    from app.subscriptions.models import BrandSubscription, SubscriptionPlan
    from app.subscriptions.payments import first_period_paid, quote

    to, brand = await owner_address(session, tenant_id)
    owner = await session.scalar(
        select(MerchantAccount)
        .join(BrandMember, BrandMember.account_id == MerchantAccount.id)
        .where(BrandMember.tenant_id == tenant_id, BrandMember.role == "OWNER", BrandMember.status == "ACTIVE")
    )
    row = (
        await session.execute(
            select(BrandSubscription, SubscriptionPlan)
            .join(SubscriptionPlan, SubscriptionPlan.id == BrandSubscription.plan_id)
            .where(BrandSubscription.tenant_id == tenant_id)
        )
    ).first()
    if not to or owner is None or row is None or row[0].billing_exempt:
        return None
    sub, plan = row
    period = sub.billing_period or "monthly"
    due = await quote(session, tenant_id, plan.code, period)
    amount = due.subscription_amount + due.setup_fee + due.tax
    store = await session.scalar(select(Store).where(Store.tenant_id == tenant_id))
    link = set_password_link(session, owner)
    first = "first year" if period == "yearly" else "first month"
    if sub.billing_provider == "razorpay" or await first_period_paid(session, tenant_id):
        pay = f"When you're happy, tell us and we'll open your store. Your {first} is already paid and starts the day your store goes live."
    else:
        pay = (
            f"When you're happy, start your journey by paying your {first} ({rupees(amount)}) from your dashboard: "
            "Plan & billing, then Pay. You can pay by UPI, card or net banking."
        )
    paragraphs = [
        f"Hi {owner.name or 'there'},",
        f"Good news: {brand} is ready for you to review.",
        *([f"Your store: {store_url(store)}"] if store is not None else []),
        f"Your dashboard: {_console('/signin')}",
        f"Sign in with this email address: {owner.email}. Choose your password with the button below "
        "(the link works once, for 7 days). Please change it later from your dashboard, under Profile, "
        "whenever you like. If you already know your password, just sign in.",
        "Have a look at your store and check your products, prices and photos. "
        "If anything needs changing, ask us from your dashboard (Settings, then Setup checklist).",
        pay,
    ]
    await _send(
        session, kind="ready-for-review", key=f"ready-for-review:{tenant_id}:{at:%Y%m%d%H%M%S}", to=owner.email,
        headline=f"{brand} is ready: review it and go live",
        paragraphs=[*paragraphs, f"Choose your password: {link}"],
        button=("Choose your password", link), tenant_id=tenant_id,
    )  # fmt: skip
    return link


async def orders_nearly_at_limit(session: AsyncSession, tenant_id: uuid.UUID, used: int, cap: int, plan_name: str) -> None:
    """80% of the month's order allowance (the 100% email is order_limit's). Caller commits."""
    if not cap or used * 100 < cap * 80 or used >= cap:
        return
    to, brand = await owner_address(session, tenant_id)
    if not to:
        return
    from app.subscriptions.entitlements import current_period_key

    await _send(
        session, kind="order-limit-80", key=f"order-limit-80:{tenant_id}:{current_period_key()}", to=to,
        headline=f"{brand} has used {used * 100 // cap}% of this month's orders",
        paragraphs=[
            f"{brand} has taken {used:,} orders this month. Your {plan_name} plan includes {cap:,} orders a month, "
            f"so {cap - used:,} remain.",
            "Orders are never refused: over the limit we'll suggest a plan that fits.",
        ],
        button=("See plans", _console("/billing")), tenant_id=tenant_id,
    )  # fmt: skip


# ---------------------------------------------------------------- sweeps


async def queue_new_order_alerts(session: AsyncSession, *, limit: int = 200, now: datetime | None = None) -> int:
    """One "you got an order" email per sale from the last day. Commits."""
    from app.integrations.order_sheets import is_sale
    from app.notifications.models import OutboxEmail
    from app.orders.constants import PaymentMethod
    from app.orders.models import Order

    now = now or datetime.now(timezone.utc)
    key = literal("new-order:") + func.cast(Order.id, OutboxEmail.dedupe_key.type)
    orders = (
        await session.scalars(
            select(Order)
            .where(is_sale(), Order.created_at >= now - NEW_ORDER_WINDOW, ~select(OutboxEmail.id).where(OutboxEmail.dedupe_key == key).exists())
            .order_by(Order.created_at)
            .limit(limit)
        )
    ).all()  # fmt: skip
    queued = 0
    for order in orders:
        to, brand = await owner_address(session, order.tenant_id)
        if not to:
            continue
        paid = (
            "Cash on delivery" if order.payment_method == PaymentMethod.CASH_ON_DELIVERY.value
            else "Paid (WhatsApp order)" if order.payment_method == PaymentMethod.WHATSAPP.value
            else "Paid online"
        )
        if await _send(
            session, kind="new-order", key=f"new-order:{order.id}", to=to,
            headline=f"New order {order.order_number} for {brand}",
            paragraphs=[
                f"You have a new order on {brand}: {order.order_number}, {_money(order.total_amount)} ({paid}).",
                "Open it in your console to pack and ship it.",
            ],
            button=("Open the order", _console(f"/orders/{order.id}")), tenant_id=order.tenant_id,
        ):  # fmt: skip
            queued += 1
    await session.commit()
    return queued


async def queue_account_notices(session: AsyncSession, *, now: datetime | None = None) -> int:
    """Renewal, overdue, product-usage and monthly-summary emails. Commits."""
    now = now or datetime.now(timezone.utc)
    queued = 0
    for job in (_subscription_notices, _product_usage_notices, _monthly_summaries):
        try:
            queued += await job(session, now)
            await session.commit()
        except Exception:  # noqa: BLE001 - one failing kind must not stop the others
            await session.rollback()
            log.exception("client notices failed", extra={"job": job.__name__})
    return queued


def _days_left(end: datetime, now: datetime) -> int:
    return max(0, math.ceil((end - now).total_seconds() / 86400))


async def _subscription_notices(session: AsyncSession, now: datetime) -> int:
    from app.subscriptions.constants import PAST_DUE_GRACE_DAYS, SubscriptionStatus
    from app.subscriptions.models import BrandSubscription, SubscriptionPlan
    from app.subscriptions.payments import quote
    from app.subscriptions.service import pause_date

    queued = 0
    rows = (await session.execute(select(BrandSubscription, SubscriptionPlan).join(SubscriptionPlan, SubscriptionPlan.id == BrandSubscription.plan_id))).all()
    for sub, plan in rows:
        if plan.code == "PLATFORM" or sub.billing_exempt:
            continue  # internal and exempt stores are never billed
        end, tid = sub.current_period_end, sub.tenant_id
        left = _days_left(end, now)
        due_on = f"{end:%d %b %Y}"
        to, brand = await owner_address(session, tid)
        if not to:
            continue
        billing = ("Open Plan & billing", _console("/billing"))

        trialing, active = sub.status == SubscriptionStatus.TRIALING.value, sub.status == SubscriptionStatus.ACTIVE.value
        # No Razorpay subscriptions are in use: every client pays by hand, so
        # plans set by the team ("manual") and recorded payments ("offline") both
        # get "payment due" reminders. Only Razorpay-billed plans are charged.
        pays_by_hand = sub.billing_provider != "razorpay"

        if trialing:
            continue  # nothing paid yet, or being built: there is no trial and no deadline to warn about

        if active and end > now:
            if left > RENEWAL_WARN_DAYS or sub.cancel_at_period_end:
                continue
            try:
                q = await quote(session, tid, plan.code, sub.billing_period)  # no setup fee once it's paid
                amount = rupees(q.total)
                if q.setup_fee:
                    amount += f" ({rupees(q.subscription_amount)} plan + {rupees(q.setup_fee)} one-time setup fee)"
            except Exception:  # noqa: BLE001 - e.g. a Custom plan without terms: no amount line
                amount = None
            if pays_by_hand:
                lines = [f"Your {plan.name} plan for {brand} runs until {due_on}.",
                         f"Payment of {amount} is due by {due_on}{'' if sub.never_auto_pause else ' to keep your store open'}." if amount else f"Your next payment is due by {due_on}."]  # fmt: skip
                headline = f"Payment due in {left} day{'s' if left != 1 else ''} for {brand}"
            else:
                lines = [f"Your {plan.name} plan for {brand} renews on {due_on}.",
                         f"{amount} will be charged automatically." if amount else "Your saved payment method will be charged."]  # fmt: skip
                headline = f"{brand} renews in {left} day{'s' if left != 1 else ''}"
            queued += await _send(session, kind="renewal-due", key=f"renewal-due:{tid}:{end:%Y-%m-%d}", to=to,
                                  headline=headline, paragraphs=lines, button=billing, tenant_id=tid)  # fmt: skip
            continue

        if sub.billing_provider == "manual" or sub.cancel_at_period_end:
            continue  # a plan set by hand rolls on by itself; a cancelled plan just ends: nothing to warn about
        if sub.status == SubscriptionStatus.PAST_DUE.value or active:  # active here: the paid period has ended
            since = sub.past_due_since or end
            pause_on = await _never_unreminded(session, sub, brand, since, now)
            if (pause_on or since + timedelta(days=PAST_DUE_GRACE_DAYS)) <= now:
                continue  # already paused, or (never pausing by itself) reminded enough; the console says so
            # Billed by hand and pausing by itself: on the day, 3 and 6 days late. Otherwise once.
            late_days = LATE_REMIND_DAYS if pause_on is not None and pays_by_hand else (0,)
            mark = max(d for d in late_days if d <= max(0, (now - since).days))
            if pause_on is not None:
                last = f"Pay by {pause_on:%d %b %Y} to keep your store open. After that it's paused (nothing is deleted)."
            elif sub.never_auto_pause:
                last = "Please pay as soon as you can. Questions? Reply to this email."
            else:  # not paused automatically; the team follows up
                last = "Please pay as soon as you can to keep your store open. Questions? Reply to this email."
            queued += await _send(
                session, kind="payment-overdue", key=f"payment-overdue:{tid}:{since:%Y-%m-%d}" + (f":{mark}" if mark else ""), to=to,
                headline=f"{brand}: your payment is overdue",
                paragraphs=[f"Your {plan.name} plan's payment was due on {since:%d %b %Y}.", last],
                button=billing, tenant_id=tid,
            )  # fmt: skip
    return queued


async def _never_unreminded(session: AsyncSession, sub, brand: str, since: datetime, now: datetime) -> datetime | None:
    """When the store pauses. If that is within a day and no overdue reminder has been sent, it gets more days first."""
    from app.lifecycle import models as life
    from app.lifecycle.service import notify
    from app.subscriptions.service import pause_date

    pause_on = pause_date(sub)
    if pause_on is None or sub.paused_at is not None or pause_on > now + timedelta(days=1):
        return pause_on
    key = f"payment-overdue:{sub.tenant_id}:{since:%Y-%m-%d}"
    reminded = await session.scalar(
        select(OutboxEmail.id).where(OutboxEmail.dedupe_key.startswith(key, autoescape=True), OutboxEmail.status == EmailStatus.SENT).limit(1)
    )
    if reminded is not None:
        return pause_on
    sub.grace_until = now + timedelta(days=UNREMINDED_DAYS)
    await notify(
        session, life.NOTE_MISSED_PAYMENT, sub.tenant_id, f"{brand}: no payment reminder has reached the owner",
        f"The store would have paused, but no reminder email was sent. It stays open {UNREMINDED_DAYS} more days: please message the owner.",
        key=f"unreminded:{sub.tenant_id}:{since:%Y-%m-%d}",
    )  # fmt: skip
    return pause_date(sub)


async def _product_usage_notices(session: AsyncSession, now: datetime) -> int:
    from app.catalogue.constants import CatalogueStatus
    from app.catalogue.models import Product
    from app.subscriptions.constants import Limit
    from app.subscriptions.entitlements import get_entitlements

    queued = 0
    counts = (
        await session.execute(
            select(Product.tenant_id, func.count())
            .where(Product.status != CatalogueStatus.ARCHIVED.value)
            .group_by(Product.tenant_id)
        )
    ).all()
    for tid, used in counts:
        cap = (await get_entitlements(session, tid)).limit(Limit.PRODUCTS)
        if not cap:
            continue
        mark = next((t for t in sorted(USAGE_THRESHOLDS, reverse=True) if used * 100 >= cap * t), None)
        if mark is None:
            continue
        to, brand = await owner_address(session, tid)
        if not to:
            continue
        left = max(0, cap - used)
        headline = f"{brand} has used all {cap:,} products on its plan" if mark == 100 else f"{brand} has used {used:,} of {cap:,} products"
        queued += await _send(
            session, kind=f"usage-products-{mark}", key=f"usage-products:{tid}:{cap}:{mark}", to=to, headline=headline,
            paragraphs=[f"You have {used:,} products; your plan includes {cap:,}, so {left:,} remain.",
                        "Upgrade your plan to add more."],
            button=("See plans", _console("/billing")), tenant_id=tid,
        )  # fmt: skip
    return queued


async def _monthly_summaries(session: AsyncSession, now: datetime) -> int:
    """Last calendar month's sales, once per brand per month (only brands that sold)."""
    from app.integrations.order_sheets import is_sale
    from app.orders.models import Order
    from app.subscriptions.order_limit import month_start

    end = month_start(now)
    start = month_start(end - timedelta(days=1))
    label = f"{start:%B %Y}"
    queued = 0
    rows = (
        await session.execute(
            select(Order.tenant_id, func.count(), func.coalesce(func.sum(Order.total_amount), 0))
            .where(is_sale(), and_(Order.created_at >= start, Order.created_at < end))
            .group_by(Order.tenant_id)
        )
    ).all()
    for tid, count, total in rows:
        to, brand = await owner_address(session, tid)
        if not to:
            continue
        queued += await _send(
            session, kind="monthly-summary", key=f"monthly-summary:{tid}:{start:%Y-%m}", to=to,
            headline=f"{brand} got {count:,} order{'s' if count != 1 else ''} in {label}",
            paragraphs=[f"In {label}, {brand} took {count:,} order{'s' if count != 1 else ''} worth {_money(total)} in total.",
                        "See the details in Reports."],
            button=("Open Reports", _console("/reports")), tenant_id=tid,
        )  # fmt: skip
    return queued
