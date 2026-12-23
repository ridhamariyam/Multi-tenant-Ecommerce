"""The owner's side: Pro only, settings, paying into the wallet, the daily summary, domain expiry, GST as Basic's extra."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from app.core.config import get_settings
from app.merchants.models import MerchantAccount
from app.notifications.models import OutboxEmail
from app.stores import expiry
from app.subscriptions.models import PlanPayment
from app.tenants.models import Tenant, TenantDomain
from app.whatsapp import models as m
from app.whatsapp import service, summary
from app.whatsapp import templates as t
from tests.brands.conftest import *  # noqa: F401,F403
from tests.brands.test_plan_changes import _store as _live
from tests.brands.test_setup_fee_online import (  # noqa: F401  (a fixture)
    _pay,
    _signed,
    _webhook,
    razorpay,
)

WA = "/api/v1/brand/whatsapp"
CHARGES = "/api/v1/brand/charges"
EVENING = datetime(2026, 12, 23, 15, tzinfo=timezone.utc)  # 8:30 pm in India


async def _pro(session, make_merchant, make_brand):
    return await _live(session, make_merchant, make_brand, plan="PRO", amount=149900, autopaid=False)


async def _phone(session, brand, phone="+919847000001"):
    owner = select(Tenant.owner_account_id).where(Tenant.id == brand.id).scalar_subquery()
    await session.execute(update(MerchantAccount).where(MerchantAccount.id == owner).values(phone=phone))
    await session.commit()


async def test_basic_has_none_of_it(platform, session, make_merchant, make_brand):
    brand = await _live(session, make_merchant, make_brand, autopaid=False)
    seen = (await platform.get(WA, headers=brand.headers)).json()["data"]
    assert (seen["available"], seen["messages"], seen["daily_summary_available"]) == (False, None, False)
    for r in (
        await platform.put(f"{WA}/settings", json={"order_updates": True}, headers=brand.headers),
        await platform.put(f"{WA}/settings", json={"daily_summary": True}, headers=brand.headers),
        await platform.post(f"{WA}/top-up", json={"amount": 20000}, headers=brand.headers),
        await platform.get(f"{WA}/campaigns", headers=brand.headers),
        await platform.post(f"{WA}/campaigns", json={"name": "a", "body": "b"}, headers=brand.headers),
    ):
        assert r.status_code == 403, r.text


async def test_pro_chooses_what_is_sent(platform, session, make_merchant, make_brand):
    brand = await _pro(session, make_merchant, make_brand)
    seen = (await platform.get(WA, headers=brand.headers)).json()["data"]
    assert seen["settings"] == {"order_updates": False, "cod_confirmation": False, "cart_reminders": False, "daily_summary": False}
    assert seen["messages"]["included"]["offer"]["total"] == 200 and seen["messages"]["included"]["order"]["total"] == 2000
    assert seen["messages"]["prices"] == {"offer": 120, "order": 20}
    r = await platform.put(f"{WA}/settings", json={"order_updates": True, "daily_limit": 50}, headers=brand.headers)
    assert r.json()["data"]["settings"]["order_updates"] is True and r.json()["data"]["messages"]["daily_limit"] == 50
    row = await service.settings_row(session, brand.id)
    assert row.order_updates_since is not None and row.cod_confirmation_since is None
    assert (await platform.put(f"{WA}/settings", json={"balance": 5}, headers=brand.headers)).status_code == 422


async def test_money_is_added_once_for_one_payment(platform, session, make_merchant, make_brand, razorpay):  # noqa: F811
    brand = await _pro(session, make_merchant, make_brand)
    for amount in (19900, 20050, 5000100):
        assert (await platform.post(f"{WA}/top-up", json={"amount": amount}, headers=brand.headers)).status_code == 400
    order = (await platform.post(f"{WA}/top-up", json={"amount": 20000}, headers=brand.headers)).json()["data"]
    assert order["amount"] == 20000
    _pay(razorpay, order["order_id"], "pay_wal")
    for _ in range(2):
        r = await platform.post(f"{CHARGES}/confirm", json=_signed(order["order_id"], "pay_wal"), headers=brand.headers)
        assert r.status_code == 200, r.text
    await _webhook(platform, razorpay["payments"]["pay_wal"], "evt_wal")
    assert (await service.settings_row(session, brand.id)).balance == 20000
    kinds = (await session.execute(select(PlanPayment.kind, PlanPayment.amount).where(PlanPayment.tenant_id == brand.id, PlanPayment.kind != "plan"))).all()
    assert [tuple(k) for k in kinds] == [("wallet", 20000)]
    # A second top-up is a new payment, not "already paid".
    again = await platform.post(f"{WA}/top-up", json={"amount": 30000}, headers=brand.headers)
    assert again.status_code == 200 and again.json()["data"]["order_id"] != order["order_id"]


async def test_the_daily_summary_goes_once_in_the_evening(platform, session, make_merchant, make_brand):
    brand = await _pro(session, make_merchant, make_brand)
    await _phone(session, brand)
    assert (await platform.put(f"{WA}/settings", json={"daily_summary": True}, headers=brand.headers)).status_code == 200
    assert (await summary.send_all(session, now=EVENING - timedelta(hours=3)))["sent"] == 0
    assert (await summary.send_all(session, now=EVENING)) == {"sent": 1, "failed": 0}
    assert (await summary.send_all(session, now=EVENING + timedelta(minutes=15)))["sent"] == 0
    mail = (await session.scalars(select(OutboxEmail).where(OutboxEmail.tenant_id == brand.id, OutboxEmail.kind == "daily-summary"))).all()
    assert len(mail) == 1 and "Orders: 0" in mail[0].text_body and "Nothing is running low." in mail[0].text_body
    msgs = (await session.scalars(select(m.WhatsAppMessage).where(m.WhatsAppMessage.tenant_id == brand.id))).all()
    assert [(x.template, x.kind, x.params[2]) for x in msgs] == [(t.DAILY_SUMMARY, m.PLATFORM, "0")]


async def test_only_pro_owners_hear_about_their_domain_on_whatsapp_and_free(platform, session, make_merchant, make_brand):
    pro = await _pro(session, make_merchant, make_brand)
    basic = await _live(session, make_merchant, make_brand, autopaid=False, reference="second")
    now = datetime.now(timezone.utc)
    for brand, name in ((pro, "pro.example"), (basic, "basic.example")):
        await _phone(session, brand, "+919847000001" if brand is pro else "+919847000002")
        session.add(TenantDomain(tenant_id=brand.id, domain=name, is_primary=True, expires_at=now + timedelta(days=6, hours=12), expiry_source="team"))
    await session.commit()
    for _ in range(2):
        await expiry.sweep(session, now=now)
    msgs = (await session.scalars(select(m.WhatsAppMessage))).all()
    assert [(x.tenant_id, x.template, x.kind) for x in msgs] == [(pro.id, t.DOMAIN_EXPIRY, m.PLATFORM)]
    await service.send_due(session, now=now)
    stats = await service.stats(session, pro.id, now)
    assert stats["included"]["order"]["used"] == 0 and stats["sent_today"] == 0


async def test_basic_can_charge_gst_only_with_the_extra(platform, session, make_merchant, make_brand, monkeypatch):
    from app.subscriptions import extras
    from app.subscriptions.entitlements import gst_allowed

    brand = await _live(session, make_merchant, make_brand, autopaid=False)
    assert not await gst_allowed(session, brand.id)
    await extras.add(session, brand.id, extras.GST_INVOICES, 1, paid_until=datetime.now(timezone.utc) + timedelta(days=20), paid=24900)
    await session.commit()
    assert await gst_allowed(session, brand.id)
    monkeypatch.setattr(get_settings(), "feature_gst_invoices", False)
    assert not await gst_allowed(session, brand.id)
