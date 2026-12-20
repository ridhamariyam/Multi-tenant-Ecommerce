"""Referrals: refer a brand, get a month free once it has paid (requirement 2026-12-12)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.subscriptions import billing
from app.subscriptions.models import BrandSubscription, PlanPayment, PlanRefund, ReferralReward
from app.subscriptions.payments import record_payment, record_refund
from app.subscriptions.referrals import settle

NOW = datetime.now(timezone.utc)


async def _pay(session, brand, *, plan="BASIC", amount=79900, days_ago=8, ref=None, provider="manual", activate=True):
    payment = await record_payment(
        session, brand.id, plan_code=plan, billing_period="monthly", amount=amount,
        paid_at=NOW - timedelta(days=days_ago), reference=ref or f"ref-{brand.subdomain}-{days_ago}",
        provider=provider, activate=activate,
    )  # fmt: skip
    await session.commit()
    return payment


async def _reward(session, brand):
    session.expire_all()
    return await session.scalar(select(ReferralReward).where(ReferralReward.referred_tenant_id == brand.id))


async def _sub(session, brand):
    session.expire_all()
    return await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))


async def test_a_brand_that_signs_up_with_a_link_is_recorded_once(session, make_merchant, make_brand):
    owner = await make_merchant("ref-owner@referrals.example.com")
    referrer = await make_brand(owner, "Ref Owner Co")

    referred = await make_brand(await make_merchant("ref-new@referrals.example.com"), "Ref New Co", referral_code=referrer.subdomain.upper())
    unknown = await make_brand(await make_merchant("ref-unknown@referrals.example.com"), "Ref Unknown", referral_code="no-such-store")
    same_owner = await make_brand(owner, "Ref Owner Second", referral_code=referrer.subdomain)

    reward = await _reward(session, referred)
    assert reward is not None and reward.referrer_tenant_id == referrer.id and reward.status == "signed_up"
    assert await _reward(session, unknown) is None
    assert await _reward(session, same_owner) is None  # no rewards for referring yourself


async def test_each_referral_that_pays_its_setup_fee_gives_a_month_at_once(session, make_merchant, make_brand):
    """Agreed rule (Dec 2026): one free month per referred business, as soon as its setup fee is paid;
    several referrals add up; the setup fee is not refundable, so a later refund of the month keeps the reward."""
    referrer = await make_brand(await make_merchant("ref-a@referrals.example.com"), "Ref A")
    today = await make_brand(await make_merchant("ref-b@referrals.example.com"), "Ref B", plan="TRIAL", referral_code=referrer.subdomain)
    paid = await make_brand(await make_merchant("ref-c@referrals.example.com"), "Ref C", plan="TRIAL", referral_code=referrer.subdomain)
    refunded = await make_brand(await make_merchant("ref-d@referrals.example.com"), "Ref D", plan="TRIAL", referral_code=referrer.subdomain)
    unpaid = await make_brand(await make_merchant("ref-e@referrals.example.com"), "Ref E", plan="TRIAL", referral_code=referrer.subdomain)
    await _pay(session, today, days_ago=0)
    await _pay(session, paid, days_ago=8)
    pro = await _pay(session, refunded, plan="PRO", amount=149900 + 150000, days_ago=2)
    await record_refund(session, pro.id, amount=149900, reason="money-back", recorded_by="ops", refunded_at=NOW - timedelta(days=1), outside_window=True)
    await session.commit()
    end_before = (await _sub(session, referrer)).current_period_end

    await settle(session)

    for brand in (today, paid, refunded):
        reward = await _reward(session, brand)
        assert (reward.status, reward.given_how) == ("given", "extended")
    assert (await _reward(session, unpaid)).status == "signed_up"  # no setup fee yet: nothing
    end_after = (await _sub(session, referrer)).current_period_end
    assert 3 * 28 <= (end_after - end_before).days <= 3 * 31  # three referrals, three months
    await settle(session)
    assert (await _sub(session, referrer)).current_period_end == end_after  # nothing twice


async def test_a_setup_fee_paid_on_its_own_earns_the_reward(session, make_merchant, make_brand):
    from app.subscriptions.models import PaymentKind
    from app.subscriptions.payments import record_charge

    referrer = await make_brand(await make_merchant("ref-fee@referrals.example.com"), "Ref Fee")
    referred = await make_brand(await make_merchant("ref-fee-new@referrals.example.com"), "Ref Fee New", plan="TRIAL", referral_code=referrer.subdomain)
    await record_charge(session, referred.id, kind=PaymentKind.SETUP_FEE, amount=50000, paid_at=NOW, reference="UPI-FEE", provider="manual")
    await session.commit()

    await settle(session)

    assert (await _reward(session, referred)).status == "given"


async def test_a_referrer_on_its_trial_gets_the_month_once_it_pays(session, make_merchant, make_brand):
    referrer = await make_brand(await make_merchant("ref-trial@referrals.example.com"), "Ref Trial", plan="TRIAL")
    referred = await make_brand(await make_merchant("ref-trial-new@referrals.example.com"), "Ref Trial New", plan="TRIAL", referral_code=referrer.subdomain)
    await _pay(session, referred)

    await settle(session)
    waiting = (await _reward(session, referred)).status
    await _pay(session, referrer, days_ago=0)
    await settle(session)

    assert waiting == "earned"
    assert (await _reward(session, referred)).status == "given"


async def test_a_razorpay_referrer_gets_a_month_refunded_from_its_latest_charge(session, make_merchant, make_brand, monkeypatch):
    calls = []

    async def fake_call(method, path, body=None):
        calls.append((method, path, body))
        if method == "GET":
            return {"items": []}
        return {"id": "rfnd_ref1"}

    monkeypatch.setattr(billing, "_call", fake_call)
    referrer = await make_brand(await make_merchant("ref-rzp@referrals.example.com"), "Ref Rzp")
    referred = await make_brand(await make_merchant("ref-rzp-new@referrals.example.com"), "Ref Rzp New", plan="TRIAL", referral_code=referrer.subdomain)
    charge = await _pay(session, referrer, plan="PRO", amount=149900 + 150000, days_ago=2, ref="pay_rzp_ref", provider="razorpay", activate=False)
    charge_id = charge.id
    sub = await _sub(session, referrer)
    sub.billing_provider = "razorpay"
    await session.commit()
    await _pay(session, referred)

    await settle(session)

    reward = await _reward(session, referred)
    assert (reward.given_how, reward.given_payment_id, reward.refund_reference) == ("refunded", charge_id, "rfnd_ref1")
    refund = await session.scalar(select(PlanRefund).where(PlanRefund.payment_id == charge_id))
    assert refund.amount == 149900 and refund.reference == "rfnd_ref1"
    post = next(c for c in calls if c[0] == "POST")
    assert post[1] == "/payments/pay_rzp_ref/refund" and post[2]["amount"] == 149900
    assert post[2]["notes"]["key"] == f"referral-{reward.id}"


async def test_the_console_shows_the_link_and_the_rewards(platform, session, make_merchant, make_brand):
    referrer = await make_brand(await make_merchant("ref-view@referrals.example.com"), "Ref View")
    referred = await make_brand(await make_merchant("ref-view-new@referrals.example.com"), "Ref View New", plan="TRIAL", referral_code=referrer.subdomain)
    await _pay(session, referred)
    await settle(session)

    data = (await platform.get("/api/v1/brand/referrals", headers=referrer.headers)).json()["data"]

    assert data["code"] == referrer.subdomain and data["link"].endswith(f"/register?ref={referrer.subdomain}")
    assert data["free_months"] == 1
    assert [(r["brand_name"], r["status"]) for r in data["referrals"]] == [("Ref View New", "given")]
    assert (await session.scalars(select(PlanPayment).where(PlanPayment.tenant_id == referrer.id))).all() == []


# ---- The referrals switch (FEATURE_REFERRALS, off by default; the suite forces it on).


def test_the_referrals_switch_defaults_to_off():
    from app.core.config import Settings

    assert Settings.model_fields["feature_referrals"].default is False


async def test_with_the_switch_off_nothing_is_settled_and_the_card_is_refused(platform, session, make_merchant, make_brand, monkeypatch):
    from app.commands import scheduler
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "feature_referrals", False)
    referrer = await make_brand(await make_merchant("ref-off@referrals.example.com"), "Ref Off")
    referred = await make_brand(await make_merchant("ref-off-new@referrals.example.com"), "Ref Off New", plan="TRIAL", referral_code=referrer.subdomain)
    await _pay(session, referred)
    end_before = (await _sub(session, referrer)).current_period_end
    refund_calls = []
    monkeypatch.setattr(billing, "refund_payment", lambda *a, **k: refund_calls.append(a))

    assert await settle(session) == {"earned": 0, "given": 0, "failed": 0}
    assert (await _reward(session, referred)).status == "signed_up"  # sign-up kept, no reward
    assert (await _sub(session, referrer)).current_period_end == end_before  # no extension
    assert refund_calls == []  # no refund
    assert "referrals" not in {job.name for job in scheduler._jobs()}
    response = await platform.get("/api/v1/brand/referrals", headers=referrer.headers)
    assert response.status_code == 403 and response.json()["error"]["code"] == "FEATURE_DISABLED"
    assert (await platform.get("/api/v1/platform/flags")).json()["data"]["referrals"] is False

    monkeypatch.setattr(get_settings(), "feature_referrals", True)
    assert "referrals" in {job.name for job in scheduler._jobs()}
