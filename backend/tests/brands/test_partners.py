"""Referral Partner Program: network rules, attribution, earnings, refunds, payouts, permissions.

The worked example (Basic): A invited B, B invited C, C brought a customer.
Sign-up Rs 1,199 -> C Rs 150, B Rs 100, A Rs 50 (Ecommee keeps Rs 899 before costs).
Month 2 Rs 699 -> C Rs 150 only (Ecommee keeps Rs 549). Month 13 -> nothing (Rs 699).
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import ConflictError, ValidationError
from app.partners import earnings, service
from app.partners.models import CommissionContract, CustomerAttribution, LedgerEntry, Partner, PartnerAlert, Payout
from app.partners.security import create_partner_token
from app.subscriptions.models import BrandSubscription
from app.subscriptions.payments import record_payment, record_refund, start_prepaid_plan

PW = "partner-test-password"
P = "/api/v1/partner"
ADMIN = "/api/v1/platform/partners"


async def _partner(session, name: str, *, invite: Partner | None = None, active: bool = True, phone: str | None = None) -> Partner:
    partner = await service.register(
        session, email=f"{name.lower().replace(' ', '.')}@partners.example.com", password=PW, name=name, phone=phone,
        city="Kochi", invite_code=invite.referral_code if invite else None, accept_terms=True,
    )  # fmt: skip
    if active:
        partner.status, partner.approved_at = "active", datetime.now(timezone.utc)
        await session.commit()
    return partner


def _h(partner: Partner) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_partner_token(partner.id, partner.token_version, 'partner_access')}"}


async def _rules(session):
    await service.seed_rules(session)
    await session.commit()


async def _customer(session, make_merchant, make_brand, name: str, code: str | None):
    """A store registered through the sign-up API with a partner code, waiting to pay (in setup)."""
    owner = await make_merchant(f"{name.lower().replace(' ', '-')}@customers.example.com")
    extra = {"partner_code": code} if code else {}
    brand = await make_brand(owner, name, plan="TRIAL", **extra)
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))
    sub.status, sub.billing_provider, sub.setup_fee_paid_at = "TRIALING", "manual", None
    await session.commit()
    return brand


async def _sign_up_payment(session, tenant_id: UUID, ref: str, at: datetime | None = None):
    """The Rs 1,199 sign-up payment (Rs 500 setup + Rs 699 first month), verified."""
    payment = await record_payment(
        session, tenant_id, plan_code="BASIC", billing_period="monthly", amount=119900, paid_at=at or datetime.now(timezone.utc),
        reference=ref, provider="razorpay", setup_fee_amount=50000, prepaid=True,
    )  # fmt: skip
    await session.commit()
    return payment


async def _monthly(session, tenant_id: UUID, ref: str, *, late_days: int = 0):
    """The next month's Rs 699, paid a day before the period ends (or `late_days` after it)."""
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == tenant_id))
    paid_at = sub.current_period_end - timedelta(days=1) + timedelta(days=late_days)
    payment = await record_payment(session, tenant_id, plan_code="BASIC", billing_period="monthly", amount=69900,
                                   paid_at=paid_at, reference=ref, provider="manual", recorded_by="ops@ecommee.example.com")  # fmt: skip
    await session.commit()
    return payment


async def _ledger(session, partner: Partner) -> list[tuple[str, int, int | None]]:
    rows = (await session.scalars(select(LedgerEntry).where(LedgerEntry.partner_id == partner.id).order_by(LedgerEntry.created_at))).all()
    return [(r.kind, r.amount, r.period_number) for r in rows]


@pytest.fixture
async def make_merchant_admin(make_merchant):
    return await make_merchant("ops@partners-admin.example.com", platform_admin=True)


@pytest.fixture
async def network(session):
    """A invited B, B invited C."""
    await _rules(session)
    a = await _partner(session, "Anu A")
    b = await _partner(session, "Biju B", invite=a)
    c = await _partner(session, "Chitra C", invite=b)
    return a, b, c


# ------------------------------------------------------------------ registration


async def test_registration_is_free_and_starts_pending(platform, session):
    response = await platform.post(f"{P}/auth/register", json={
        "email": "new@partners.example.com", "password": PW, "name": "New Partner", "accept_terms": True,
    })  # fmt: skip

    assert response.status_code == 201, response.text
    data = response.json()["data"]
    assert data["partner"]["status"] == "pending" and data["partner"]["referral_code"].startswith("EP")
    assert data["partner"]["has_inviter"] is False
    assert await session.scalar(select(func.count()).select_from(LedgerEntry)) == 0  # signing up earns nothing


async def test_terms_must_be_accepted(platform):
    response = await platform.post(f"{P}/auth/register", json={"email": "t@partners.example.com", "password": PW, "name": "T P"})
    assert response.status_code == 400


async def test_registration_through_an_invitation(platform, session, network):
    a, _, _ = network
    response = await platform.post(f"{P}/auth/register", json={
        "email": "invited@partners.example.com", "password": PW, "name": "Invited One", "accept_terms": True, "invite_code": a.referral_code,
    })  # fmt: skip

    assert response.status_code == 201, response.text
    joined = await session.scalar(select(Partner).where(Partner.email == "invited@partners.example.com"))
    assert joined.parent_id == a.id and joined.invite_slot == 2  # B already has slot 1
    assert await session.scalar(select(func.count()).select_from(LedgerEntry)) == 0  # recruiting earns nothing


async def test_three_direct_partners_at_most(session, network):
    a, _, _ = network
    await _partner(session, "Second Child", invite=a)
    await _partner(session, "Third Child", invite=a)

    with pytest.raises(ConflictError):
        await _partner(session, "Fourth Child", invite=a)
    assert await session.scalar(select(func.count()).where(Partner.parent_id == a.id)) == 3


async def test_concurrent_invitations_never_exceed_three(engine, session):
    await _rules(session)
    parent = await _partner(session, "Busy Parent")
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async def join(n: int):
        async with factory() as own:
            try:
                await service.register(own, email=f"race{n}@partners.example.com", password=PW, name=f"Race {n}", phone=None,
                                       city=None, invite_code=parent.referral_code, accept_terms=True)  # fmt: skip
                return "ok"
            except (ConflictError, ValidationError):
                return "refused"

    results = await asyncio.gather(*(join(n) for n in range(6)))

    assert results.count("ok") == 3 and results.count("refused") == 3
    parent_id = parent.id
    session.expire_all()
    slots = sorted((await session.scalars(select(Partner.invite_slot).where(Partner.parent_id == parent_id))).all())
    assert slots == [1, 2, 3]


async def test_an_invitation_from_an_unknown_or_pending_partner_is_refused(session):
    await _rules(session)
    pending = await _partner(session, "Still Pending", active=False)
    with pytest.raises(ValidationError):
        await _partner(session, "Wants In", invite=pending)


async def test_the_network_cannot_be_rewired_through_the_api(platform, session, network):
    _, b, c = network
    response = await platform.patch(f"{P}/me", json={"name": "Chitra C", "parent_id": str(b.id), "invite_slot": 3}, headers=_h(c))
    assert response.status_code == 200
    await session.refresh(c)
    assert c.parent_id == b.id and c.invite_slot == 1  # unknown fields are ignored; the parent never changes


async def test_a_partner_cannot_be_its_own_parent(session):
    from sqlalchemy.exc import IntegrityError

    await _rules(session)
    p = await _partner(session, "Loop Self")
    p.parent_id, p.invite_slot = p.id, 1
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


# ------------------------------------------------------------- the worked example


async def test_a_b_c_and_a_basic_customer(session, make_merchant, make_brand, network):
    a, b, c = network
    brand = await _customer(session, make_merchant, make_brand, "Kerala Silks", c.referral_code)
    attribution = await session.scalar(select(CustomerAttribution).where(CustomerAttribution.tenant_id == brand.id))
    assert attribution.status == "pending" and attribution.partner_id == c.id
    assert await session.scalar(select(func.count()).select_from(LedgerEntry)) == 0  # nothing before a verified payment

    await _sign_up_payment(session, brand.id, "pay_signup_1")

    assert await _ledger(session, c) == [("sales_commission", 15000, 1)]
    assert await _ledger(session, b) == [("reward_level1", 10000, None)]
    assert await _ledger(session, a) == [("reward_level2", 5000, None)]
    paid_out = 15000 + 10000 + 5000
    assert 119900 - paid_out == 89900  # Ecommee keeps Rs 899 before operating costs

    await start_prepaid_plan(session, brand.id)  # the store goes live; month 1 starts
    await session.commit()
    await _monthly(session, brand.id, "pay_month_2")

    assert await _ledger(session, c) == [("sales_commission", 15000, 1), ("sales_commission", 15000, 2)]
    assert len(await _ledger(session, b)) == 1 and len(await _ledger(session, a)) == 1  # once only
    assert 69900 - 15000 == 54900

    for n in range(3, 14):  # months 3..13
        await _monthly(session, brand.id, f"pay_month_{n}")

    commissions = [r for r in await _ledger(session, c) if r[0] == "sales_commission"]
    assert [r[2] for r in commissions] == list(range(1, 13))  # 12 paid months, then nothing
    contract = await session.scalar(select(CommissionContract).where(CommissionContract.tenant_id == brand.id))
    assert contract.ended_at is not None and "12" in contract.end_reason
    assert await _ledger(session, b) == [("reward_level1", 10000, None)] and await _ledger(session, a) == [("reward_level2", 5000, None)]


async def test_missing_upstream_rewards_go_to_nobody(session, make_merchant, make_brand):
    await _rules(session)
    solo = await _partner(session, "Solo Seller")
    brand = await _customer(session, make_merchant, make_brand, "Solo Store", solo.referral_code)

    await _sign_up_payment(session, brand.id, "pay_solo")

    assert await _ledger(session, solo) == [("sales_commission", 15000, 1)]
    assert await session.scalar(select(func.count()).select_from(LedgerEntry)) == 1


async def test_no_reward_beyond_two_levels(session, make_merchant, make_brand, network):
    a, b, c = network
    d = await _partner(session, "Deepa D", invite=c)  # A -> B -> C -> D
    brand = await _customer(session, make_merchant, make_brand, "Deep Store", d.referral_code)

    await _sign_up_payment(session, brand.id, "pay_deep")

    assert await _ledger(session, d) == [("sales_commission", 15000, 1)]
    assert await _ledger(session, c) == [("reward_level1", 10000, None)]
    assert await _ledger(session, b) == [("reward_level2", 5000, None)]
    assert await _ledger(session, a) == []


async def test_unlimited_customers(session, make_merchant, make_brand, network):
    _, _, c = network
    for n in range(5):
        brand = await _customer(session, make_merchant, make_brand, f"Shop Number {n}", c.referral_code)
        await _sign_up_payment(session, brand.id, f"pay_many_{n}")
    assert len(await _ledger(session, c)) == 5


async def test_an_invalid_code_attributes_nothing(session, make_merchant, make_brand, network):
    brand = await _customer(session, make_merchant, make_brand, "Typo Store", "EPNOPE999")
    await _sign_up_payment(session, brand.id, "pay_typo")
    assert await session.scalar(select(func.count()).where(CustomerAttribution.tenant_id == brand.id)) == 0
    assert await session.scalar(select(func.count()).select_from(LedgerEntry)) == 0


async def test_self_referral_is_refused_and_flagged(session, make_merchant, make_brand):
    await _rules(session)
    me = await _partner(session, "Self Seller")
    owner = await make_merchant("self.seller@partners.example.com")  # the partner's own email
    brand = await make_brand(owner, "My Own Store", plan="TRIAL", partner_code=me.referral_code)

    assert await session.scalar(select(func.count()).where(CustomerAttribution.tenant_id == brand.id)) == 0
    assert await session.scalar(select(func.count()).where(PartnerAlert.kind == "self_referral")) == 1


async def test_a_customer_is_attributed_once(session, make_merchant, make_brand, network):
    _, b, c = network
    brand = await _customer(session, make_merchant, make_brand, "Once Store", c.referral_code)

    assert await service.capture_signup(session, code=b.referral_code, tenant_id=brand.id, owner_email=None, owner_phone=None) is False
    with pytest.raises(ConflictError):
        await service.assign_customer(session, tenant_id=brand.id, code=b.referral_code, reason="move it", actor="ops@ecommee.example.com")
    assert await session.scalar(select(func.count()).where(CustomerAttribution.tenant_id == brand.id)) == 1


async def test_the_same_payment_twice_earns_once(session, make_merchant, make_brand, network):
    _, _, c = network
    brand = await _customer(session, make_merchant, make_brand, "Twice Store", c.referral_code)
    payment = await _sign_up_payment(session, brand.id, "pay_dupe")

    await earnings.on_plan_payment(session, payment)  # a replayed webhook reaching the hook again
    await session.commit()
    await _sign_up_payment(session, brand.id, "pay_dupe")  # the same Razorpay payment recorded again

    assert await _ledger(session, c) == [("sales_commission", 15000, 1)]
    assert await session.scalar(select(func.count()).select_from(LedgerEntry)) == 3


async def test_a_missed_month_earns_nothing_and_a_lapse_ends_the_contract(session, make_merchant, make_brand, network):
    _, _, c = network
    brand = await _customer(session, make_merchant, make_brand, "Lapse Store", c.referral_code)
    await _sign_up_payment(session, brand.id, "pay_lapse_1")
    await start_prepaid_plan(session, brand.id)
    await session.commit()

    await _monthly(session, brand.id, "pay_lapse_back", late_days=40)  # cancelled / stopped paying, then came back

    assert [r for r in await _ledger(session, c) if r[0] == "sales_commission"] == [("sales_commission", 15000, 1)]
    contract = await session.scalar(select(CommissionContract).where(CommissionContract.tenant_id == brand.id))
    assert contract.ended_at is not None and "lapsed" in contract.end_reason
    assert await session.scalar(select(func.count()).where(PartnerAlert.kind == "after_contract_end")) == 1


async def test_yearly_and_other_plans_are_not_decided(session, make_merchant, make_brand, network):
    _, _, c = network
    brand = await _customer(session, make_merchant, make_brand, "Yearly Store", c.referral_code)
    await record_payment(session, brand.id, plan_code="BASIC", billing_period="yearly", amount=50000 + 768900,
                         paid_at=datetime.now(timezone.utc), reference="pay_yearly", provider="razorpay",
                         setup_fee_amount=50000, prepaid=True)  # fmt: skip
    await session.commit()

    assert [r[0] for r in await _ledger(session, c)] == []  # no commission on yearly (not decided)
    assert await session.scalar(select(func.count()).where(PartnerAlert.kind == "yearly_payment")) == 1


async def test_pro_earns_nothing_until_its_amounts_are_set(session, make_merchant, make_brand, network):
    _, _, c = network
    brand = await _customer(session, make_merchant, make_brand, "Pro Store", c.referral_code)
    await record_payment(session, brand.id, plan_code="PRO", billing_period="monthly", amount=299900, paid_at=datetime.now(timezone.utc),
                         reference="pay_pro", provider="razorpay", setup_fee_amount=150000, prepaid=True)  # fmt: skip
    await session.commit()

    assert await session.scalar(select(func.count()).select_from(LedgerEntry)) == 0
    assert await session.scalar(select(func.count()).where(PartnerAlert.kind == "rule_missing")) == 1


async def test_a_new_rule_never_changes_an_existing_customers_terms(platform, session, make_merchant, make_brand, make_merchant_admin, network):
    _, _, c = network
    brand = await _customer(session, make_merchant, make_brand, "Frozen Store", c.referral_code)
    await _sign_up_payment(session, brand.id, "pay_frozen_1")
    response = await platform.post(f"{ADMIN}/rules", json={
        "plan_code": "BASIC", "effective_from": datetime.now(timezone.utc).isoformat(), "monthly_commission": 20000,
        "commission_months": 6, "level1_reward": 0, "level2_reward": 0,
    }, headers=make_merchant_admin.headers)  # fmt: skip
    assert response.status_code == 201, response.text

    await start_prepaid_plan(session, brand.id)
    await session.commit()
    await _monthly(session, brand.id, "pay_frozen_2")

    assert [r for r in await _ledger(session, c) if r[0] == "sales_commission"][-1] == ("sales_commission", 15000, 2)


# --------------------------------------------------------------- refunds & reversals


async def test_a_full_refund_reverses_what_the_payment_earned(session, make_merchant, make_brand, network):
    a, b, c = network
    brand = await _customer(session, make_merchant, make_brand, "Refund Store", c.referral_code)
    payment = await _sign_up_payment(session, brand.id, "pay_refund")

    await record_refund(session, payment.id, amount=payment.subscription_amount, reason="Changed their mind",
                        recorded_by="ops@ecommee.example.com", outside_window=True)  # fmt: skip
    await session.commit()

    for partner in (a, b, c):
        assert sum(amount for _, amount, _ in await _ledger(session, partner)) == 0
    statuses = set((await session.scalars(select(LedgerEntry.status))).all())
    assert statuses == {"reversed"}
    overview = await _overview(session, c)
    assert overview["total_earnings"] == 0


async def test_a_partial_refund_only_raises_an_alert(session, make_merchant, make_brand, network):
    _, _, c = network
    brand = await _customer(session, make_merchant, make_brand, "Partial Store", c.referral_code)
    payment = await _sign_up_payment(session, brand.id, "pay_partial")

    await record_refund(session, payment.id, amount=39900, reason="Partial", recorded_by="ops@ecommee.example.com", outside_window=True)
    await session.commit()

    assert await _ledger(session, c) == [("sales_commission", 15000, 1)]
    assert await session.scalar(select(func.count()).where(PartnerAlert.kind == "partial_refund")) == 1


async def test_reversing_a_paid_earning_takes_it_from_the_next_payout(session, make_merchant, make_brand, network):
    _, _, c = network
    brand = await _customer(session, make_merchant, make_brand, "Clawback Store", c.referral_code)
    await _sign_up_payment(session, brand.id, "pay_claw")
    entry = await session.scalar(select(LedgerEntry).where(LedgerEntry.partner_id == c.id))
    entry.status = "paid"
    await session.commit()

    reversal = await earnings.reverse(session, entry, reason="Chargeback", actor="ops@ecommee.example.com")
    await session.commit()

    assert reversal.amount == -15000 and reversal.status == "available" and entry.status == "paid"
    assert (await service.balances(session, c.id))["available"] == -15000
    assert await earnings.reverse(session, entry, reason="again", actor="ops@ecommee.example.com") is None  # once only


# ------------------------------------------------------------- settle & payouts


async def test_earnings_wait_for_go_live_and_the_hold(session, make_merchant, make_brand, network):
    _, _, c = network
    brand = await _customer(session, make_merchant, make_brand, "Hold Store", c.referral_code)
    await _sign_up_payment(session, brand.id, "pay_hold")
    later = datetime.now(timezone.utc) + timedelta(days=8)

    assert await earnings.settle(session) == 0  # still in the 7-day hold
    assert await earnings.settle(session, now=later) == 0  # hold over, but the store is not live: still refundable
    await start_prepaid_plan(session, brand.id)
    await session.commit()
    assert await earnings.settle(session, now=later) == 3
    assert set((await session.scalars(select(LedgerEntry.status))).all()) == {"approved"}


async def test_payout_flow_and_no_double_payout(platform, session, make_merchant, make_brand, make_merchant_admin, network):
    _, _, c = network
    brand = await _customer(session, make_merchant, make_brand, "Payout Store", c.referral_code)
    await _sign_up_payment(session, brand.id, "pay_payout")
    await start_prepaid_plan(session, brand.id)
    await session.commit()
    await earnings.settle(session, now=datetime.now(timezone.utc) + timedelta(days=8))
    admin = make_merchant_admin.headers
    entry = await session.scalar(select(LedgerEntry).where(LedgerEntry.partner_id == c.id))

    no_account = await platform.post(f"{P}/payouts", headers=_h(c))
    assert no_account.status_code == 409
    saved = await platform.put(f"{P}/payout-account", json={"method": "upi", "holder_name": "Chitra C", "upi_id": "chitra@okbank"}, headers=_h(c))
    assert saved.status_code == 200 and saved.json()["data"]["masked"] == "ch***@okbank"
    assert (await platform.post(f"{ADMIN}/{c.id}/payout-account/verify", headers=admin)).status_code == 200
    assert (await platform.post(f"{ADMIN}/ledger/release", json={"entry_ids": [str(entry.id)]}, headers=admin)).json()["data"]["released"] == 1

    first = await platform.post(f"{P}/payouts", headers=_h(c))
    second = await platform.post(f"{P}/payouts", headers=_h(c))
    assert first.status_code == 201, first.text
    assert first.json()["data"]["amount"] == 15000
    assert second.status_code == 409  # one request at a time; the same rows cannot be asked for twice
    payout_id = first.json()["data"]["id"]

    assert (await platform.post(f"{ADMIN}/payouts/{payout_id}", json={"action": "paid", "reference": "UTR1"}, headers=admin)).status_code == 409
    assert (await platform.post(f"{ADMIN}/payouts/{payout_id}", json={"action": "approve"}, headers=admin)).status_code == 200
    no_ref = await platform.post(f"{ADMIN}/payouts/{payout_id}", json={"action": "paid"}, headers=admin)
    assert no_ref.status_code == 400
    paid = await platform.post(f"{ADMIN}/payouts/{payout_id}", json={"action": "paid", "reference": "UTR123456"}, headers=admin)
    assert paid.status_code == 200
    entry_id, headers = entry.id, _h(c)
    session.expire_all()
    assert (await session.get(LedgerEntry, entry_id)).status == "paid"
    assert (await session.get(Payout, UUID(payout_id))).reference == "UTR123456"
    nothing_left = await platform.post(f"{P}/payouts", headers=headers)
    assert nothing_left.status_code == 409


async def test_a_failed_payout_makes_the_money_available_again(session, make_merchant, make_brand, network):
    _, _, c = network
    brand = await _customer(session, make_merchant, make_brand, "Fail Store", c.referral_code)
    await _sign_up_payment(session, brand.id, "pay_fail")
    entry = await session.scalar(select(LedgerEntry).where(LedgerEntry.partner_id == c.id))
    entry.status = "available"
    await service.save_payout_account(session, c, method="bank", holder_name="Chitra C", upi_id=None, account_number="123456789012", ifsc="SBIN0001234")
    from app.partners.models import PayoutAccount

    account = await session.scalar(select(PayoutAccount).where(PayoutAccount.partner_id == c.id))
    assert account.masked == "A/c ****9012 · SBIN" and "123456789012" not in account.details_encrypted
    account.verified_at = datetime.now(timezone.utc)
    await session.commit()

    payout = await service.request_payout(session, c)
    await service.decide_payout(session, payout.id, action="approve", actor="ops", reference=None, note=None)
    await service.decide_payout(session, payout.id, action="failed", actor="ops", reference=None, note="Bank rejected")
    await session.commit()

    await session.refresh(entry)
    assert entry.status == "available"
    again = await service.request_payout(session, c)
    assert again.amount == 15000


# ------------------------------------------------------------ dashboard & access


async def _overview(session, partner):
    from app.partners.portal import overview

    return await overview(session, partner)


async def test_the_dashboard_shows_only_what_the_partner_should_see(platform, session, make_merchant, make_brand, network):
    a, b, c = network
    brand = await _customer(session, make_merchant, make_brand, "Visible Store", c.referral_code)
    await _sign_up_payment(session, brand.id, "pay_visible")

    overview = (await platform.get(f"{P}/overview", headers=_h(c))).json()["data"]
    assert overview["total_earnings"] == 15000 and overview["sales_commissions"] == 15000 and overview["direct_customers"] == 1
    customers = (await platform.get(f"{P}/customers", headers=_h(c))).json()["data"]
    assert customers[0]["business_name"] == "Visible Store" and customers[0]["months_left"] == 11
    assert not ({"email", "phone", "owner", "orders", "revenue"} & set(customers[0]))

    tree = (await platform.get(f"{P}/network", headers=_h(a))).json()["data"]
    assert tree["slots_left"] == 2 and tree["partners"][0]["name"] == "Biju B."[:-1] or tree["partners"][0]["name"] == "Biju B."
    child = tree["partners"][0]
    assert not ({"email", "phone", "earned", "payout_account"} & set(child))
    assert child["partners"][0]["name"] == "Chitra C." and child["partners"][0]["rewards_to_you"] == 5000

    links = (await platform.get(f"{P}/links", headers=_h(c))).json()["data"]
    assert links["customer_link"].endswith(f"/register?partner={c.referral_code}")
    assert links["partner_link"].endswith(f"/partner/register?invite={c.referral_code}")


async def test_links_stop_inviting_when_the_slots_are_full(platform, session, network):
    a, _, _ = network
    await _partner(session, "Fill Two", invite=a)
    await _partner(session, "Fill Three", invite=a)
    links = (await platform.get(f"{P}/links", headers=_h(a))).json()["data"]
    assert links["partner_link"] is None and links["slots_left"] == 0


async def test_partner_tokens_are_not_merchant_tokens(platform, session, network, brand_a):
    _, _, c = network
    assert (await platform.get("/api/v1/platform/auth/me", headers=_h(c))).status_code == 401
    assert (await platform.get(f"{P}/me", headers=brand_a.owner.headers)).status_code == 401
    assert (await platform.get(f"{ADMIN}", headers=_h(c))).status_code == 401
    assert (await platform.get(f"{ADMIN}", headers=brand_a.owner.headers)).status_code == 403  # not a platform admin


async def test_a_suspended_partner_is_signed_out(platform, session, network, make_merchant_admin):
    _, _, c = network
    headers = _h(c)
    response = await platform.post(f"{ADMIN}/{c.id}/status", json={"action": "suspend", "reason": "Spam"}, headers=make_merchant_admin.headers)
    assert response.status_code == 200
    assert (await platform.get(f"{P}/me", headers=headers)).status_code == 401
    login = await platform.post(f"{P}/auth/login", json={"email": c.email, "password": PW})
    assert login.status_code == 401


async def test_admin_actions_are_audited(platform, session, make_merchant_admin):
    from app.subscriptions.models import PlatformAuditEvent

    await _rules(session)
    pending = await _partner(session, "Wait Approve", active=False)
    response = await platform.post(f"{ADMIN}/{pending.id}/status", json={"action": "approve"}, headers=make_merchant_admin.headers)

    assert response.status_code == 200
    event = await session.scalar(select(PlatformAuditEvent).where(PlatformAuditEvent.action == "partners.approve"))
    assert event is not None and event.actor_email == make_merchant_admin.account.email


async def test_ledger_csv_escapes_formulas(platform, session, make_merchant, make_brand, make_merchant_admin, network):
    _, _, c = network
    brand = await _customer(session, make_merchant, make_brand, "Csv Store", c.referral_code)
    await _sign_up_payment(session, brand.id, "pay_csv")
    entry = await session.scalar(select(LedgerEntry).where(LedgerEntry.partner_id == c.id))
    entry.note = "=HYPERLINK(1)"
    await session.commit()

    response = await platform.get(f"{ADMIN}/ledger.csv", headers=make_merchant_admin.headers)

    assert response.status_code == 200 and "'=HYPERLINK(1)" in response.text and "150.00" in response.text


async def test_everything_is_off_while_the_flag_is_off(platform, session, monkeypatch, make_merchant, make_brand):
    from app.core.config import Settings, get_settings

    assert Settings.model_fields["feature_partners"].default is False
    await _rules(session)
    partner = await _partner(session, "Flag Off")
    monkeypatch.setattr(get_settings(), "feature_partners", False)

    assert (await platform.get(f"{P}/me", headers=_h(partner))).status_code == 403
    assert (await platform.post(f"{P}/auth/register", json={"email": "x@partners.example.com", "password": PW, "name": "X Y", "accept_terms": True})).status_code == 403
    brand = await _customer(session, make_merchant, make_brand, "Flag Store", partner.referral_code)
    await _sign_up_payment(session, brand.id, "pay_flag")
    assert await session.scalar(select(func.count()).where(CustomerAttribution.tenant_id == brand.id)) == 0
    assert await session.scalar(select(func.count()).select_from(LedgerEntry)) == 0


async def test_the_team_corrects_a_partners_details_and_the_change_is_logged(platform, session, make_merchant_admin, network):
    a, b, _ = network
    old_version = a.token_version
    saved = await platform.put(f"{ADMIN}/{a.id}", json={"name": "Anu Abraham", "email": "Anu.New@Partners.example.com", "phone": "9876543210", "city": "Kochi"}, headers=make_merchant_admin.headers)
    clash = await platform.put(f"{ADMIN}/{b.id}", json={"name": b.name, "email": "anu.new@partners.example.com"}, headers=make_merchant_admin.headers)
    refused = await platform.put(f"{ADMIN}/{a.id}", json={"name": "X", "email": "x@partners.example.com"}, headers=_h(b))

    assert saved.status_code == 200, saved.text
    await session.refresh(a)
    assert (a.name, a.email, a.phone, a.city) == ("Anu Abraham", "anu.new@partners.example.com", "9876543210", "Kochi")
    assert a.token_version == old_version + 1
    assert clash.status_code == 409
    assert refused.status_code in (401, 403)
