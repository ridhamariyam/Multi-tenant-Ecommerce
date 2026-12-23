"""Super admin deletes a client: for good when nothing was ever paid or ordered, otherwise closed with its records kept."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.audit.models import AuditLog
from app.brands.models import BrandMember
from app.catalogue.models import Category, Product
from app.core.config import get_settings
from app.core.storage import get_storage
from app.lifecycle import removal
from app.merchants.models import MerchantAccount
from app.models.base import Base
from app.notifications import client_notices
from app.notifications.models import OutboxEmail
from app.subscriptions.models import BrandSubscription, PlanPayment, PlatformAuditEvent, SubscriptionCheckout
from app.tenants.models import Tenant
from tests.brands.conftest import create_sellable_product, open_store
from tests.brands.test_autopay_safety import rzp  # noqa: F401  (a fixture)
from tests.brands.test_plan_payments import _pay

CLIENTS = "/api/v1/platform/admin/clients"


@pytest.fixture
async def admin(make_merchant):
    return await make_merchant("ops@removal.example.com", platform_admin=True)


def _url(brand, what):
    return f"{CLIENTS}/{brand.id}/{what}"


async def _do(platform, admin, brand, what, name):
    return await platform.post(_url(brand, what), json={"confirm_name": name}, headers=admin.headers)


async def test_a_client_who_never_paid_or_sold_is_deleted_for_good(platform, session, admin, make_merchant, make_brand):
    owner = await make_merchant("owner@removal.example.com")
    brand = await make_brand(owner, "Test Shop", plan="TRIAL", subdomain="testshop")
    other = await make_brand(await make_merchant("other@removal.example.com"), "Other Shop")
    await create_sellable_product(platform, brand, "Shirt")
    kept = await create_sellable_product(platform, other, "Saree")
    parent = await session.scalar(select(Category).where(Category.tenant_id == brand.id))
    session.add(Category(tenant_id=brand.id, name="Child", parent_id=parent.id))
    await session.commit()
    mine, theirs = f"{brand.id}/photo.png", f"{other.id}/photo.png"
    for key in (mine, theirs):
        await get_storage().save(b"x", key=key, content_type="image/png")
    check = (await platform.get(_url(brand, "removal"), headers=admin.headers)).json()["data"]
    owner_id, brand_id = owner.account.id, brand.id

    done = await _do(platform, admin, brand, "delete", " test  shop ")

    assert check == {"action": "delete", "keeps": [], "reason": None}
    assert done.status_code == 200, done.text
    assert done.json()["data"]["logins_removed"] == 1
    assert await session.scalar(select(Tenant.id).where(Tenant.id == brand_id)) is None
    assert await session.scalar(select(MerchantAccount.id).where(MerchantAccount.id == owner_id)) is None
    for table in Base.metadata.sorted_tables:  # nothing of the store is left anywhere, except the team's own log
        if "tenant_id" in table.c and table.name != "platform_audit_events":
            assert await session.scalar(select(func.count()).select_from(table).where(table.c.tenant_id == brand_id)) == 0, table.name
    event = await session.scalar(select(PlatformAuditEvent).where(PlatformAuditEvent.action == "client.deleted"))
    assert event.actor_email == "ops@removal.example.com" and "Test Shop" in event.summary
    assert await get_storage().read(mine, max_bytes=10) is None
    # The other store is untouched, and the address is free again.
    assert await get_storage().read(theirs, max_bytes=10) is not None
    assert await session.scalar(select(Product.id).where(Product.id == uuid.UUID(kept["id"]))) is not None
    again = await make_brand(await make_merchant("again@removal.example.com"), "Test Shop Again", plan="TRIAL", subdomain="testshop")
    assert again.subdomain == "testshop"


async def test_a_login_with_another_store_or_the_teams_own_is_kept(platform, session, admin, make_merchant, make_brand):
    owner = await make_merchant("two@removal.example.com")
    first = await make_brand(owner, "First", plan="PRO")
    second = await make_brand(owner, "Second", plan="PRO")
    owner_id, second_id = owner.account.id, second.id
    assert (await _do(platform, admin, first, "delete", "First")).json()["data"]["logins_removed"] == 0
    assert await session.scalar(select(BrandMember.tenant_id).where(BrandMember.account_id == owner_id)) == second_id
    own = await make_brand(admin, "Ops Try", plan="TRIAL")
    assert (await _do(platform, admin, own, "delete", "Ops Try")).json()["data"]["logins_removed"] == 0


async def test_a_client_who_paid_is_closed_and_every_record_is_kept(platform, session, admin, make_merchant, make_brand):
    owner = await make_merchant("paid@removal.example.com")
    brand = await make_brand(owner, "Paid Shop", plan="TRIAL")
    assert (await _pay(platform, admin, brand, amount=119900, ref="UPI-CLOSE", days_ago=28)).status_code == 201
    await open_store(session, brand)
    check = (await platform.get(_url(brand, "removal"), headers=admin.headers)).json()["data"]

    refused = await _do(platform, admin, brand, "delete", "Paid Shop")
    closed = await _do(platform, admin, brand, "close", "Paid Shop")

    assert check["action"] == "close" and check["keeps"] == ["payments to Ecommee"]
    assert refused.status_code == 409 and "records are kept" in refused.json()["message"]
    assert closed.status_code == 200, closed.text
    assert closed.json()["data"]["closed_at"] is not None
    assert await session.scalar(select(func.count()).select_from(PlanPayment).where(PlanPayment.tenant_id == brand.id)) == 1
    # Shop and dashboard shut.
    assert (await platform.get("/api/v1/storefront/resolve", headers={"X-Storefront-Host": f"{brand.subdomain}.localhost"})).status_code != 200
    assert (await platform.post(f"/api/v1/brands/{brand.id}/switch", headers=owner.headers)).status_code == 403
    assert (await _do(platform, admin, brand, "close", "Paid Shop")).status_code == 409
    # No reminder ever goes to a closed client, before or after the due date.
    before = await session.scalar(select(func.count()).select_from(OutboxEmail))
    for days in (0, 3, 40):
        await client_notices.queue_account_notices(session, now=datetime.now(timezone.utc) + timedelta(days=days))
    assert await session.scalar(select(func.count()).select_from(OutboxEmail)) == before


async def test_a_closed_client_can_be_reopened(platform, session, admin, make_merchant, make_brand):
    owner = await make_merchant("back@removal.example.com")
    brand = await make_brand(owner, "Back Shop", plan="TRIAL")
    await _pay(platform, admin, brand, amount=119900, ref="UPI-BACK")
    await _do(platform, admin, brand, "close", "Back Shop")

    back = await platform.post(f"/api/v1/platform/admin/brands/{brand.id}/activate", headers=admin.headers)

    assert back.status_code == 200, back.text
    data = (await platform.get(f"{CLIENTS}/{brand.id}", headers=admin.headers)).json()["data"]
    assert data["closed_at"] is None and data["paused"] is False
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id).execution_options(populate_existing=True))
    assert sub.cancel_at_period_end is False
    assert (await platform.post(f"/api/v1/brands/{brand.id}/switch", headers=owner.headers)).status_code == 200


async def _autopay(session, rzp, brand, external="sub_live1"):  # noqa: F811
    rzp["subs"][external] = {"id": external, "status": "active"}
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id))
    sub.billing_provider, sub.external_subscription_id = "razorpay", external
    session.add(SubscriptionCheckout(tenant_id=brand.id, plan_code="BASIC", billing_period="monthly", razorpay_subscription_id="sub_waiting", status="OPEN"))
    rzp["subs"]["sub_waiting"] = {"id": "sub_waiting", "status": "created"}
    await session.commit()


async def test_closing_stops_every_automatic_payment_first(platform, session, admin, rzp, make_merchant, make_brand):  # noqa: F811
    brand = await make_brand(await make_merchant("auto@removal.example.com"), "Auto Shop", plan="TRIAL")
    await _pay(platform, admin, brand, amount=119900, ref="UPI-AUTO")
    await _autopay(session, rzp, brand)

    assert (await _do(platform, admin, brand, "close", "Auto Shop")).status_code == 200

    assert {s["status"] for s in rzp["subs"].values()} == {"cancelled"}


@pytest.mark.parametrize("what", ["close", "delete"])
async def test_nothing_changes_when_razorpay_cannot_stop_the_payment(what, platform, session, admin, rzp, make_merchant, make_brand):  # noqa: F811
    brand = await make_brand(await make_merchant(f"stuck-{what}@removal.example.com"), "Stuck Shop", plan="TRIAL")
    if what == "close":
        await _pay(platform, admin, brand, amount=119900, ref="UPI-STUCK")
    await _autopay(session, rzp, brand)
    rzp["no_cancel"] = True

    refused = await _do(platform, admin, brand, what, "Stuck Shop")
    await session.rollback()

    assert refused.status_code == 409 and "nothing was changed" in refused.json()["message"]
    tenant = await session.get(Tenant, brand.id, populate_existing=True)
    assert tenant.is_active and tenant.closed_at is None
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == brand.id).execution_options(populate_existing=True))
    assert sub.external_subscription_id == "sub_live1"


async def test_the_name_must_match_and_only_the_team_can(platform, session, admin, make_merchant, make_brand):
    owner = await make_merchant("safe@removal.example.com")
    brand = await make_brand(owner, "Safe Shop", plan="TRIAL")
    for what in ("delete", "close"):
        wrong = await _do(platform, admin, brand, what, "Another Shop")
        assert wrong.status_code == 400 and "exactly" in wrong.json()["message"]
        assert (await platform.post(_url(brand, what), json={"confirm_name": "Safe Shop"}, headers=owner.headers)).status_code == 403
        assert (await platform.post(_url(brand, what), json={"confirm_name": "Safe Shop"})).status_code == 401
    assert await session.scalar(select(Tenant.is_active).where(Tenant.id == brand.id)) is True


async def test_the_demo_store_and_ecommees_own_store_are_protected(platform, session, admin, monkeypatch, make_merchant, make_brand):
    demo = await make_brand(await make_merchant("demo@removal.example.com"), "Demo", plan="TRIAL")
    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == demo.id))
    sub.billing_exempt = True
    own = await make_brand(await make_merchant("own@removal.example.com"), "Own", plan="TRIAL")
    slug = await session.scalar(select(Tenant.slug).where(Tenant.id == own.id))
    monkeypatch.setattr(get_settings(), "seed_tenant_slug", slug)
    await session.commit()
    for brand, name in ((demo, "Demo"), (own, "Own")):
        assert (await platform.get(_url(brand, "removal"), headers=admin.headers)).json()["data"]["action"] == "refused"
        for what in ("delete", "close"):
            assert (await _do(platform, admin, brand, what, name)).status_code == 409
    assert await session.scalar(select(func.count()).select_from(Tenant).where(Tenant.id.in_([demo.id, own.id]), Tenant.is_active)) == 2


async def test_a_payment_just_started_must_settle_first(platform, session, admin, make_merchant, make_brand):
    from app.charges.models import ChargeOrder

    brand = await make_brand(await make_merchant("mid@removal.example.com"), "Mid Pay", plan="TRIAL")
    order = ChargeOrder(tenant_id=brand.id, purpose="template", amount=50000, razorpay_order_id="order_mid", status="OPEN")
    session.add(order)
    await session.commit()
    early = await _do(platform, admin, brand, "delete", "Mid Pay")
    assert early.status_code == 409 and "last hour" in early.json()["message"]
    order.created_at = datetime.now(timezone.utc) - timedelta(hours=2)
    await session.commit()
    assert (await _do(platform, admin, brand, "delete", "Mid Pay")).status_code == 200


async def test_a_money_record_the_check_does_not_know_about_still_stops_it(platform, session, admin, monkeypatch, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("unknown@removal.example.com"), "Unknown Money", plan="TRIAL")
    await _pay(platform, admin, brand, amount=119900, ref="UPI-UNKNOWN")

    async def nothing(*_):
        return []

    monkeypatch.setattr(removal, "history", nothing)
    refused = await _do(platform, admin, brand, "delete", "Unknown Money")
    assert refused.status_code == 409
    assert await session.scalar(select(func.count()).select_from(PlanPayment).where(PlanPayment.tenant_id == brand.id)) == 1
    assert await session.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.tenant_id == brand.id)) > 0


@pytest.mark.parametrize("prefix", ["", "/", "private/", "pending/", "private", f"../{uuid.uuid4()}/"])
async def test_only_one_stores_own_folder_can_be_emptied(prefix):
    with pytest.raises(ValueError):
        await get_storage().delete_prefix(prefix)


def test_every_table_is_emptied_before_the_ones_it_points_to():
    """Any record a store can hold, now or added later, is deleted in an order the database accepts."""
    tables = list(removal._tenant_tables())
    order = {table.name: n for n, table in enumerate(tables)}
    for table in tables:
        for fk in table.foreign_keys:
            target = fk.column.table.name
            if target == table.name:  # one statement deletes all its rows: only RESTRICT objects to that
                assert fk.ondelete != "RESTRICT", f"{target} points at itself"
            elif target in order and not (fk.ondelete or "").startswith(("CASCADE", "SET NULL")):  # those two clear themselves
                assert order[table.name] < order[target], f"{table.name} -> {target}"
