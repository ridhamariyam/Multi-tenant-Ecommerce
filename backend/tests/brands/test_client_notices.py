"""Ecommee -> client account emails: welcome, payment received, trial / renewal / overdue, products used up."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.notifications.client_notices import queue_account_notices
from app.notifications.models import OutboxEmail
from app.subscriptions.constants import SubscriptionStatus
from app.subscriptions.models import BrandSubscription, SubscriptionPlan
from tests.brands.conftest import create_product

ADMIN = "/api/v1/platform/admin"


async def _emails(session, kind, to=None):
    query = select(OutboxEmail).where(OutboxEmail.kind == kind)
    if to:
        query = query.where(OutboxEmail.to_address == to)
    return (await session.scalars(query)).all()


async def _sub(session, brand):
    return await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))


async def test_signing_up_sends_a_welcome_email(platform, session):
    response = await platform.post(
        "/api/v1/platform/auth/register",
        json={"name": "Asha Nair", "email": "asha@welcome.example.com", "password": "a-long-password-1"},
    )
    assert response.status_code == 201, response.text

    (row,) = await _emails(session, "account-created")
    assert row.to_address == "asha@welcome.example.com"
    assert "Hi Asha" in row.text_body and "has been created" in row.text_body


async def test_a_recorded_payment_sends_a_receipt_email(platform, session, make_merchant, make_brand):
    ops = await make_merchant("ops@notices.example.com", platform_admin=True)
    brand = await make_brand(await make_merchant("owner@paid.example.com"), "Paid Co", plan="TRIAL")

    response = await platform.post(
        f"{ADMIN}/brands/{brand.id}/payments",
        json={"plan_code": "BASIC", "billing_period": "monthly", "amount": 119900,
              "paid_at": datetime.now(timezone.utc).isoformat(), "reference": "upi-notice-1"},
        headers=ops.headers,
    )  # fmt: skip
    assert response.status_code in (200, 201), response.text

    (row,) = await _emails(session, "payment-received")
    assert row.to_address == "owner@paid.example.com"
    assert "₹1,199.00" in row.text_body and "Basic" in row.text_body


async def test_trial_ending_is_sent_at_three_days_and_one_day(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("owner@trial.example.com"), "Trial Co", plan="TRIAL")
    now = datetime.now(timezone.utc)
    sub = await _sub(session, brand)
    sub.current_period_end = now + timedelta(days=2, hours=12)
    await session.commit()

    await queue_account_notices(session, now=now)
    await queue_account_notices(session, now=now + timedelta(hours=1))  # same window: no repeat
    assert len(await _emails(session, "trial-ending")) == 1
    await queue_account_notices(session, now=now + timedelta(days=2))
    rows = await _emails(session, "trial-ending")
    assert len(rows) == 2 and any("1 day left" in r.subject for r in rows)


async def test_a_manual_plan_gets_a_payment_due_email_with_the_amount(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("owner@renew.example.com"), "Renew Co", plan="BASIC")
    now = datetime.now(timezone.utc)
    sub = await _sub(session, brand)
    sub.current_period_end, sub.billing_provider, sub.setup_fee_paid_at = now + timedelta(days=4), "offline", now
    await session.commit()

    await queue_account_notices(session, now=now)

    (row,) = await _emails(session, "renewal-due", "owner@renew.example.com")
    assert row.subject.startswith("Payment due in 4 days")
    assert "₹699.00" in row.text_body


async def test_an_ended_hand_billed_period_is_reminded_once_without_a_pause_threat(session, make_merchant, make_brand):
    late = await make_brand(await make_merchant("owner@late.example.com"), "Late Co", plan="BASIC")
    gone = await make_brand(await make_merchant("owner@gone.example.com"), "Gone Co", plan="BASIC")
    now = datetime.now(timezone.utc)
    for brand, ended in ((late, 2), (gone, 10)):
        sub = await _sub(session, brand)
        sub.current_period_start = now - timedelta(days=ended + 30)
        sub.current_period_end, sub.billing_provider = now - timedelta(days=ended), "offline"
    await session.commit()

    await queue_account_notices(session, now=now)

    (row,) = await _emails(session, "payment-overdue")
    assert row.to_address == "owner@late.example.com"
    assert "paused" not in row.text_body and "Please pay" in row.text_body


async def test_products_used_up_warns_at_80_and_100_percent(platform, session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("owner@full.example.com"), "Full Co", plan="BASIC")
    plan = await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == "BASIC"))
    plan.product_limit = 5
    sub = await _sub(session, brand)
    sub.status, sub.current_period_end = SubscriptionStatus.ACTIVE.value, datetime.now(timezone.utc) + timedelta(days=20)
    await session.commit()
    for n in range(4):
        await create_product(platform, brand, f"Shirt {n}")

    await queue_account_notices(session)
    (row,) = await _emails(session, "usage-products-80")
    assert "4 of 5 products" in row.subject and "1 remain" in row.text_body

    await create_product(platform, brand, "Shirt 4")
    await queue_account_notices(session)
    await queue_account_notices(session)
    assert len(await _emails(session, "usage-products-100")) == 1


async def test_the_demo_owner_never_gets_mail(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("demo-owner@ecomme.invalid"), "Demo Co", plan="TRIAL")
    sub = await _sub(session, brand)
    sub.current_period_end = datetime.now(timezone.utc) + timedelta(days=1)
    await session.commit()

    await queue_account_notices(session)

    assert not await _emails(session, "trial-ending")


async def test_an_unpaid_trial_that_ended_says_the_store_is_paused(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("owner@ended.example.com"), "Ended Co", plan="TRIAL")
    now = datetime.now(timezone.utc)
    sub = await _sub(session, brand)
    sub.current_period_start, sub.current_period_end = now - timedelta(days=8), now - timedelta(hours=3)
    await session.commit()

    await queue_account_notices(session, now=now)

    (row,) = await _emails(session, "payment-overdue")
    assert row.subject == "Ended Co's free trial has ended" and "paused" in row.text_body


async def test_a_plan_set_by_hand_gets_a_payment_due_email(session, make_merchant, make_brand):
    # No Razorpay subscriptions are set up: clients pay by hand, plans set by the team included.
    brand = await make_brand(await make_merchant("owner@byhand.example.com"), "By Hand Co", plan="BASIC")
    now = datetime.now(timezone.utc)
    sub = await _sub(session, brand)
    sub.billing_provider, sub.current_period_end, sub.setup_fee_paid_at = "manual", now + timedelta(days=2), now
    await session.commit()

    await queue_account_notices(session, now=now)

    (row,) = await _emails(session, "renewal-due", "owner@byhand.example.com")
    assert row.subject.startswith("Payment due in 2 days") and "₹699.00" in row.text_body
    assert "charged automatically" not in row.text_body


async def test_a_razorpay_trial_gets_no_pay_before_reminder(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("owner@card.example.com"), "Card Co", plan="TRIAL")
    sub = await _sub(session, brand)
    sub.billing_provider, sub.current_period_end = "razorpay", datetime.now(timezone.utc) + timedelta(days=1)
    await session.commit()

    await queue_account_notices(session)

    assert not await _emails(session, "trial-ending")


async def _due_in_four_days(session, brand, *, setup_paid: bool):
    now = datetime.now(timezone.utc)
    sub = await _sub(session, brand)
    sub.billing_provider, sub.current_period_end = "manual", now + timedelta(days=4)
    sub.setup_fee_paid_at = now - timedelta(days=20) if setup_paid else None
    await session.commit()
    await queue_account_notices(session, now=now)


async def test_a_paid_setup_fee_is_never_asked_for_again(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("owner@setup-paid.example.com"), "Setup Paid Co", plan="BASIC")

    await _due_in_four_days(session, brand, setup_paid=True)

    (row,) = await _emails(session, "renewal-due", "owner@setup-paid.example.com")
    assert "Payment of ₹699.00 is due" in row.text_body and "setup" not in row.text_body


async def test_an_unpaid_setup_fee_is_named_in_the_reminder(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("owner@setup-due.example.com"), "Setup Due Co", plan="BASIC")

    await _due_in_four_days(session, brand, setup_paid=False)

    (row,) = await _emails(session, "renewal-due", "owner@setup-due.example.com")
    assert "₹1,199.00 (₹699.00 plan + ₹500.00 one-time setup fee)" in row.text_body


async def test_recording_the_setup_fee_sends_a_receipt_and_drops_it_from_reminders(platform, session, make_merchant, make_brand):
    ops = await make_merchant("ops@setup.example.com", platform_admin=True)
    brand = await make_brand(await make_merchant("owner@setup-later.example.com"), "Setup Later Co", plan="BASIC")

    response = await platform.post(
        f"{ADMIN}/brands/{brand.id}/payments",
        json={"kind": "setup_fee", "plan_code": "BASIC", "billing_period": "monthly", "amount": 50000, "paid_at": datetime.now(timezone.utc).isoformat(), "reference": "upi-setup-1"},
        headers=ops.headers,
    )  # fmt: skip
    assert response.status_code in (200, 201), response.text
    (receipt,) = await _emails(session, "payment-received", "owner@setup-later.example.com")
    assert "₹500.00" in receipt.text_body and "one-time setup fee" in receipt.text_body

    now = datetime.now(timezone.utc)
    sub = await _sub(session, brand)
    sub.billing_provider, sub.current_period_end = "manual", now + timedelta(days=4)
    await session.commit()
    await queue_account_notices(session, now=now)
    (row,) = await _emails(session, "renewal-due", "owner@setup-later.example.com")
    assert "Payment of ₹699.00 is due" in row.text_body


# ------------------------------------------------- stores in setup (hotfix 2026-12-17)


async def _in_setup(session, brand, *, ends_in_days: float):
    """Billed by hand, setup fee paid, first month not paid: what the team gives a client it is building for."""
    sub = await _sub(session, brand)
    now = datetime.now(timezone.utc)
    assert sub.status == SubscriptionStatus.TRIALING.value and sub.billing_provider == "manual"
    sub.setup_fee_paid_at = now - timedelta(days=2)
    sub.current_period_end = now + timedelta(days=ends_in_days)
    await session.commit()
    return sub


async def test_a_store_in_setup_gets_no_trial_emails_before_or_after_its_date(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("owner@setup.example.com"), "Setup Co", plan="TRIAL")
    await _in_setup(session, brand, ends_in_days=2.5)
    now = datetime.now(timezone.utc)

    for later in (0, 2, 4, 10):  # 3 days left, 1 day left, ended, long ended
        await queue_account_notices(session, now=now + timedelta(days=later))

    rows = (await session.scalars(select(OutboxEmail).where(OutboxEmail.to_address == "owner@setup.example.com"))).all()
    assert [r for r in rows if r.kind in ("trial-ending", "payment-overdue", "renewal-due")] == []
    assert not any("trial" in (r.subject + r.text_body).lower() for r in rows)


async def test_a_self_registered_trial_without_a_setup_fee_still_gets_trial_emails(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("owner@selfreg.example.com"), "Selfreg Co", plan="TRIAL")
    sub = await _sub(session, brand)
    assert sub.setup_fee_paid_at is None
    now = datetime.now(timezone.utc)
    sub.current_period_end = now + timedelta(days=2, hours=12)
    await session.commit()

    await queue_account_notices(session, now=now)
    await queue_account_notices(session, now=now + timedelta(days=3))

    assert len(await _emails(session, "trial-ending", "owner@selfreg.example.com")) == 1
    (ended,) = await _emails(session, "payment-overdue", "owner@selfreg.example.com")
    assert "free trial has ended" in ended.subject and "paused" in ended.text_body


async def test_moving_a_store_to_review_emails_the_owner_to_review_and_pay(platform, session, make_merchant, make_brand):
    ops = await make_merchant("ops@review-mail.example.com", platform_admin=True)
    brand = await make_brand(await make_merchant("owner@review-mail.example.com"), "Review Co", plan="TRIAL")
    await _in_setup(session, brand, ends_in_days=5)

    moved = await platform.put(f"{ADMIN}/clients/{brand.id}/setup", json={"stage": "REVIEW"}, headers=ops.headers)
    again = await platform.put(f"{ADMIN}/clients/{brand.id}/setup", json={"free_revisions": 2}, headers=ops.headers)

    assert moved.status_code == 200 and again.status_code == 200, moved.text
    (mail,) = await _emails(session, "ready-for-review", "owner@review-mail.example.com")  # once: only the move sends it
    assert "Review Co is ready" in mail.subject
    assert "ready for you to review" in mail.text_body and "Plan & billing, then Pay" in mail.text_body
    assert "₹699" in mail.text_body
    # Ecommee's own look: its logo on navy, the WhatsApp line in the footer.
    assert "/ecommee/brand/email-logo.png" in mail.html_body and 'alt="Ecommee"' in mail.html_body
    assert "wa.me/" in mail.html_body
    # How to get in: the dashboard, the login email and a one-time set-password link (never a password).
    assert "/signin" in mail.text_body and "owner@review-mail.example.com" in mail.text_body
    link = moved.json()["data"]["set_password_link"]
    assert link and "/reset-password?token=" in link and link in mail.text_body and link in mail.html_body
    assert "change it later" in mail.text_body and again.json()["data"]["set_password_link"] is None

    # The team sees it in the emails list (subject, status), never its body with the link.
    listed = (await platform.get(f"{ADMIN}/emails", params={"tenant_id": str(brand.id)}, headers=ops.headers)).json()["data"]
    review_mail = next(e for e in listed if e["kind"] == "ready-for-review")
    assert review_mail["subject"].startswith("Review Co is ready") and review_mail["status"] == "PENDING"
    assert "text_body" not in review_mail and link not in str(listed)
    owner_only = await platform.get(f"{ADMIN}/emails", headers=(await make_merchant("not-ops@review-mail.example.com")).headers)
    assert owner_only.status_code in (401, 403)

    # The link really sets the password, once.
    token = link.split("token=")[1]
    reset = await platform.post("/api/v1/platform/auth/password/reset", json={"token": token, "password": "a-new-password-1"})
    login = await platform.post("/api/v1/platform/auth/login", json={"email": "owner@review-mail.example.com", "password": "a-new-password-1"})
    assert reset.status_code == 200, reset.text
    assert login.status_code == 200, login.text


def test_every_email_ecommee_sends_its_clients_is_allowed_when_only_client_emails_go_out():
    """With EMAIL_AUDIENCE=clients only listed kinds are queued: a new Ecommee email left off the list is dropped silently."""
    import pathlib
    import re

    from app.notifications.email import CLIENT_KINDS

    sources = [pathlib.Path(p) for p in ("app/notifications/client_notices.py", "app/lifecycle/router.py", "app/partners/admin_router.py")]
    kinds = {k for p in sources for k in re.findall(r'kind="([a-z0-9-]+)"', p.read_text())}
    assert {"ready-for-review", "salesperson-invite", "partner-invite"} <= kinds
    assert kinds - CLIENT_KINDS == set()
