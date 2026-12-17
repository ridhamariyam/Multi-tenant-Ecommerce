"""Messages and AI images: allowance first, then packs (oldest first), hard stop, no races."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.subscriptions import metering
from app.subscriptions.constants import ALL_FEATURES, SubscriptionStatus
from app.subscriptions.metering import QuotaExhaustedError
from app.subscriptions.models import CreditPack, CustomPlanTerms, UsageCounter
from app.subscriptions.service import SubscriptionService


async def _custom(session, make_merchant, make_brand, *, messages: int, images: int = 0, label="meter"):
    brand = await make_brand(await make_merchant(f"{label}@metering.example.com"), f"{label.title()} Brand", plan="CUSTOM")
    session.add(CustomPlanTerms(
        tenant_id=brand.id, monthly_price=100000, yearly_price=1000000, setup_fee=0, product_limit=None,
        staff_limit=None, published_look_limit=None, monthly_message_quota=messages, monthly_ai_images=images,
        features=ALL_FEATURES,
    ))  # fmt: skip
    await session.commit()
    return brand


async def _pack(session, brand_id, kind: str, credits: int, *, days_ago: int, used: int = 0) -> CreditPack:
    pack = CreditPack(
        tenant_id=brand_id, kind=kind, pack_code="TEST", credits_total=credits, credits_used=used, amount=1,
        purchased_at=datetime.now(timezone.utc) - timedelta(days=days_ago), payment_ref=f"pay_{uuid.uuid4().hex}",
    )
    session.add(pack)
    await session.commit()
    return pack


async def _state(session, brand_id, kind="message"):
    session.expire_all()
    counter = await session.scalar(select(UsageCounter).where(UsageCounter.tenant_id == brand_id, UsageCounter.kind == kind))
    packs = (await session.scalars(select(CreditPack).where(CreditPack.tenant_id == brand_id).order_by(CreditPack.purchased_at))).all()
    return counter, [p.credits_used for p in packs]


async def test_the_allowance_is_used_first_then_packs_oldest_first(session, make_merchant, make_brand):
    brand = await _custom(session, make_merchant, make_brand, messages=3)
    await _pack(session, brand.id, "message", 2, days_ago=10)  # older
    await _pack(session, brand.id, "message", 5, days_ago=1)  # newer

    sources = []
    for _ in range(7):
        r = await metering.reserve(session, brand.id, "message")
        sources.append("allowance" if r.allowance_units else "pack")

    counter, packs = await _state(session, brand.id)
    assert sources == ["allowance"] * 3 + ["pack"] * 4
    assert (counter.allowance_used, counter.pack_used) == (3, 4)
    assert packs == [2, 2]  # the older pack is emptied first


async def test_nothing_left_is_a_hard_stop(session, make_merchant, make_brand):
    brand = await _custom(session, make_merchant, make_brand, messages=1)

    await metering.reserve(session, brand.id, "message")
    with pytest.raises(QuotaExhaustedError) as refused:
        await metering.reserve(session, brand.id, "message")

    assert refused.value.error_code.value == "QUOTA_EXHAUSTED"
    counter, _ = await _state(session, brand.id)
    assert (counter.allowance_used, counter.pack_used) == (1, 0)


async def test_a_multi_unit_reservation_is_all_or_nothing(session, make_merchant, make_brand):
    brand = await _custom(session, make_merchant, make_brand, messages=0, images=2)
    await _pack(session, brand.id, "ai_image", 1, days_ago=1)

    with pytest.raises(QuotaExhaustedError):
        await metering.reserve(session, brand.id, "ai_image", 4)  # 2 + 1 available
    counter, packs = await _state(session, brand.id, "ai_image")
    assert counter is None and packs == [0]  # the refusal rolled everything back

    held = await metering.reserve(session, brand.id, "ai_image", 3)
    assert (held.allowance_units, sum(held.pack_units.values())) == (2, 1)


async def test_fifty_parallel_sends_against_ten_left_send_exactly_ten(session, make_merchant, make_brand):
    brand = await _custom(session, make_merchant, make_brand, messages=6)
    await _pack(session, brand.id, "message", 4, days_ago=2)  # 6 + 4 = 10 left
    sent = []

    async def send(i: int):
        try:
            await metering.reserve(session, brand.id, "message")
        except QuotaExhaustedError:
            return False
        sent.append(i)  # the provider is called only after a successful reservation
        return True

    results = await asyncio.gather(*(send(i) for i in range(50)))

    assert sum(results) == 10 and len(sent) == 10
    counter, packs = await _state(session, brand.id)
    assert (counter.allowance_used, counter.pack_used) == (6, 4) and packs == [4]


async def test_a_failed_send_gives_its_unit_back(session, make_merchant, make_brand):
    brand = await _custom(session, make_merchant, make_brand, messages=1)
    await _pack(session, brand.id, "message", 1, days_ago=1)

    first = await metering.reserve(session, brand.id, "message")  # allowance
    second = await metering.reserve(session, brand.id, "message")  # pack
    await metering.release(session, second)
    await metering.release(session, first)

    counter, packs = await _state(session, brand.id)
    assert (counter.allowance_used, counter.pack_used) == (0, 0) and packs == [0]
    # The stored form (as an AI job keeps it) releases the same way.
    held = await metering.reserve(session, brand.id, "message", 2)
    await metering.release(session, metering.Reservation.from_json(brand.id, held.to_json()))
    counter, packs = await _state(session, brand.id)
    assert (counter.allowance_used, counter.pack_used) == (0, 0) and packs == [0]


async def test_a_trial_gets_zero_even_with_a_pack(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("trial@metering.example.com"), "Trial Meter", plan="TRIAL")
    await _pack(session, brand.id, "message", 100, days_ago=1)

    with pytest.raises(QuotaExhaustedError):
        await metering.reserve(session, brand.id, "message")
    with pytest.raises(QuotaExhaustedError):
        await metering.reserve(session, brand.id, "ai_image")
    assert await metering.has_room(session, brand.id, "message") is False


async def test_each_month_starts_from_zero_by_its_period_key(session, make_merchant, make_brand):
    brand = await _custom(session, make_merchant, make_brand, messages=1)
    last_month = datetime.now(timezone.utc).replace(day=1) - timedelta(days=1)

    await metering.reserve(session, brand.id, "message", now=last_month)
    with pytest.raises(QuotaExhaustedError):
        await metering.reserve(session, brand.id, "message", now=last_month)
    this_month = await metering.reserve(session, brand.id, "message")

    assert this_month.allowance_units == 1
    periods = (await session.scalars(select(UsageCounter.period).where(UsageCounter.tenant_id == brand.id).order_by(UsageCounter.period))).all()
    assert len(periods) == 2


async def test_one_brands_pack_is_never_used_by_another(session, make_merchant, make_brand):
    rich = await _custom(session, make_merchant, make_brand, messages=0, label="rich")
    poor = await _custom(session, make_merchant, make_brand, messages=0, label="poor")
    await _pack(session, rich.id, "message", 50, days_ago=1)

    with pytest.raises(QuotaExhaustedError):
        await metering.reserve(session, poor.id, "message")
    assert (await metering.reserve(session, rich.id, "message")).pack_units


# ------------------------------------------------------------------ phone OTP through the API


@pytest.fixture
def otp(monkeypatch):
    monkeypatch.setattr(get_settings(), "otp_provider", "mock")
    sent: list[str] = []
    from app.auth import otp as otp_module

    async def fake_send(self, phone):
        sent.append(phone)

    monkeypatch.setattr(otp_module.MockOtp, "send", fake_send)
    return sent


async def _store(platform, brand):
    await platform.post("/api/v1/brand/store/publish", json={"published": True}, headers=brand.headers)
    return {"Host": f"{brand.subdomain}.localhost"}


async def test_basic_has_no_phone_otp(platform, make_merchant, make_brand, otp):
    brand = await make_brand(await make_merchant("basic-otp@metering.example.com"), "Basic OTP", plan="BASIC")
    host = await _store(platform, brand)

    response = await platform.post("/api/v1/auth/otp/send", json={"phone": "9812345678"}, headers=host)

    assert response.status_code == 403 and response.json()["error"]["code"] == "FEATURE_NOT_IN_PLAN"
    assert otp == []


async def test_growth_sends_and_signs_in_with_a_code(platform, session, make_merchant, make_brand, otp):
    # Phone sign-in and messages aren't offered right now: switch both on for this store's plan.
    from sqlalchemy import update

    from app.subscriptions.models import SubscriptionPlan

    brand = await make_brand(await make_merchant("growth-otp@metering.example.com"), "Growth OTP", plan="PRO", features=("phone_otp",))
    await session.execute(update(SubscriptionPlan).where(SubscriptionPlan.code == "PRO").values(monthly_message_quota=500))
    await session.commit()
    host = await _store(platform, brand)

    sent = await platform.post("/api/v1/auth/otp/send", json={"phone": "9812345678"}, headers=host)
    wrong = await platform.post("/api/v1/auth/otp/verify", json={"phone": "9812345678", "code": "000000"}, headers=host)
    right = await platform.post("/api/v1/auth/otp/verify", json={"phone": "9812345678", "code": "123456"}, headers=host)

    assert sent.status_code == 200 and otp == ["+919812345678"], sent.text
    assert wrong.status_code == 401
    assert right.status_code == 200 and right.json()["data"]["access_token"]


async def test_used_up_messages_hide_otp_and_refuse_to_send_but_email_still_works(platform, session, make_merchant, make_brand, otp):
    brand = await _custom(session, make_merchant, make_brand, messages=1, label="spent")
    host = await _store(platform, brand)
    assert (await platform.get("/api/v1/storefront/auth-methods", headers=host)).json()["data"]["phone_otp"] is True
    assert (await platform.post("/api/v1/auth/otp/send", json={"phone": "9812345601"}, headers=host)).status_code == 200

    refused = await platform.post("/api/v1/auth/otp/send", json={"phone": "9812345602"}, headers=host)
    methods = (await platform.get("/api/v1/storefront/auth-methods", headers=host)).json()["data"]
    signup = await platform.post("/api/v1/auth/email/signup", json={"email": "still@works.example", "password": "Still-Works-42"}, headers=host)

    assert refused.status_code == 403 and refused.json()["error"]["code"] == "QUOTA_EXHAUSTED"
    assert otp == ["+919812345601"]  # the provider was not called for the refused send
    assert methods["phone_otp"] is False and methods["email_password"] is True and methods["guest_checkout"] is True
    assert signup.status_code == 201


async def test_a_failed_sms_releases_the_message(platform, session, make_merchant, make_brand, monkeypatch):
    monkeypatch.setattr(get_settings(), "otp_provider", "mock")
    from app.auth import otp as otp_module
    from app.core.exceptions import ServiceUnavailableError

    async def broken(self, phone):
        raise ServiceUnavailableError("MSG91 is down")

    monkeypatch.setattr(otp_module.MockOtp, "send", broken)
    brand = await _custom(session, make_merchant, make_brand, messages=1, label="flaky")
    host = await _store(platform, brand)

    failed = await platform.post("/api/v1/auth/otp/send", json={"phone": "9812345603"}, headers=host)

    assert failed.status_code == 503
    counter, _ = await _state(session, brand.id)
    assert counter.allowance_used == 0  # still there for the next try


async def test_quota_warnings_go_out_at_80_and_100_percent_once(session, make_merchant, make_brand):
    from app.notifications.models import OutboxEmail
    from app.notifications.platform_emails import quota_warnings

    brand = await _custom(session, make_merchant, make_brand, messages=5, label="warned")
    kinds = []
    for _ in range(5):
        await metering.reserve(session, brand.id, "message")
        await quota_warnings(session, brand.id, "message")
        kinds.append(sorted((await session.scalars(select(OutboxEmail.kind).where(OutboxEmail.tenant_id == brand.id))).all()))

    assert kinds[2] == []  # 3/5 = 60%
    assert kinds[3] == ["quota-80"]  # 4/5
    assert kinds[4] == ["quota-100", "quota-80"]  # 5/5, and 80% not sent twice


async def test_operators_see_usage_per_brand(platform, session, make_merchant, make_brand):
    admin = await make_merchant("ops@metering.example.com", platform_admin=True)
    brand = await _custom(session, make_merchant, make_brand, messages=10, images=4, label="watched")
    await metering.reserve(session, brand.id, "message", 3)
    await _pack(session, brand.id, "ai_image", 50, days_ago=1)

    rows = (await platform.get("/api/v1/platform/admin/usage", headers=admin.headers)).json()["data"]
    row = next(r for r in rows if r["brand_id"] == str(brand.id))

    assert (row["messages_used"], row["messages_allowance"]) == (3, 10)
    assert (row["ai_images_used"], row["ai_images_allowance"], row["ai_image_pack_credits"]) == (0, 4, 50)
    assert (await platform.get("/api/v1/platform/admin/usage", headers=brand.owner.headers)).status_code == 403


async def test_the_usage_table_never_calls_a_store_in_setup_a_trial(platform, session, make_merchant, make_brand):
    from datetime import datetime, timedelta, timezone

    from app.subscriptions.models import BrandSubscription

    admin = await make_merchant("ops-stage@metering.example.com", platform_admin=True)
    building = await make_brand(await make_merchant("building@metering.example.com"), "Building Co", plan="TRIAL")
    trial = await make_brand(await make_merchant("selfsign@metering.example.com"), "Self Sign Co", plan="TRIAL")
    demo = await make_brand(await make_merchant("demo-stage@metering.example.com"), "Demo Co", plan="BASIC")
    subs = {s.tenant_id: s for s in (await session.scalars(select(BrandSubscription))).all()}
    subs[building.id].billing_provider = "manual"
    subs[building.id].setup_fee_paid_at = datetime.now(timezone.utc) - timedelta(days=1)
    subs[demo.id].billing_exempt = True
    await session.commit()

    rows = {r["brand_id"]: r for r in (await platform.get("/api/v1/platform/admin/usage", headers=admin.headers)).json()["data"]}

    assert rows[str(building.id)]["stage"] == "in setup"
    assert rows[str(trial.id)]["stage"] == "trial"
    assert rows[str(demo.id)]["stage"] == "exempt"


async def test_change_plan_upgrade_raises_the_allowance_at_once(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("upgrade@metering.example.com"), "Upgrade Meter", plan="BASIC")
    with pytest.raises(QuotaExhaustedError):
        await metering.reserve(session, brand.id, "message")

    # No plan includes messages right now (WhatsApp API not offered): give the
    # retired Growth row some, to keep the allowance path covered.
    from sqlalchemy import update

    from app.subscriptions.models import SubscriptionPlan

    await session.execute(update(SubscriptionPlan).where(SubscriptionPlan.code == "GROWTH").values(monthly_message_quota=500))
    await SubscriptionService(session, brand.id).change_plan("GROWTH", SubscriptionStatus.ACTIVE)

    assert (await metering.reserve(session, brand.id, "message")).allowance_units == 1
