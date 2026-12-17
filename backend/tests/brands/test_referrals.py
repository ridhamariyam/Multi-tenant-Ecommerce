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


async def test_a_paid_referral_gives_the_referrer_a_month_after_the_refund_window(session, make_merchant, make_brand):
    referrer = await make_brand(await make_merchant("ref-a@referrals.example.com"), "Ref A")
    early = await make_brand(await make_merchant("ref-b@referrals.example.com"), "Ref B", plan="TRIAL", referral_code=referrer.subdomain)
    paid = await make_brand(await make_merchant("ref-c@referrals.example.com"), "Ref C", plan="TRIAL", referral_code=referrer.subdomain)
    refunded = await make_brand(await make_merchant("ref-d@referrals.example.com"), "Ref D", plan="TRIAL", referral_code=referrer.subdomain)
    await _pay(session, early, days_ago=3)
    await _pay(session, paid, days_ago=8)
    pro = await _pay(session, refunded, plan="PRO", amount=149900 + 150000, days_ago=8)
    await record_refund(session, pro.id, amount=149900, reason="money-back", recorded_by="ops", refunded_at=NOW - timedelta(days=6), outside_window=True)
    await session.commit()
    end_before = (await _sub(session, referrer)).current_period_end

    await settle(session)

    assert (await _reward(session, early)).status == "signed_up"  # still inside its 7 days
    assert (await _reward(session, refunded)).status == "signed_up"  # refunded: no reward
    given = await _reward(session, paid)
    assert (given.status, given.given_how) == ("given", "extended")
    end_after = (await _sub(session, referrer)).current_period_end
    assert 28 <= (end_after - end_before).days <= 31
    await settle(session)
    assert (await _sub(session, referrer)).current_period_end == end_after  # nothing twice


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
