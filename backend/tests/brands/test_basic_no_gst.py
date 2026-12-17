"""No GST on Basic (user, 2026-12-18): prices are final, checkout needs no HSN or
GST rate, and the setup checklist asks nothing about tax. Plans with features keep GST."""

from __future__ import annotations

from app.pricing.tax_engine import TaxEngine
from app.stores.setup import checklist
from app.tenants.models import Tenant


async def test_basic_charges_no_gst_and_asks_nothing_about_it(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("basic@no-gst.example.com"), "Basic No GST", plan="BASIC")

    profile = await TaxEngine(session, brand.id).profile()
    assert profile.enabled is False
    assert profile.charges_rate is None

    tenant = await session.get(Tenant, brand.id)
    groups = {item.group for item in await checklist(session, tenant)}
    assert "Tax & invoicing" not in groups


async def test_a_plan_with_features_keeps_gst(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("growth@no-gst.example.com"), "Growth Keeps GST", plan="GROWTH")

    assert (await TaxEngine(session, brand.id).profile()).enabled is True

    tenant = await session.get(Tenant, brand.id)
    keys = {item.key for item in await checklist(session, tenant)}
    assert {"gst", "tax_rates", "charges_tax"} <= keys


async def test_a_billing_perk_on_the_basic_plan_does_not_bring_gst_back(session, make_merchant, make_brand):
    """A Basic plan row with first_month_refund on (seen in a local database) still charges no GST."""
    from sqlalchemy import select

    from app.subscriptions.models import SubscriptionPlan

    brand = await make_brand(await make_merchant("perk@no-gst.example.com"), "Perk Basic", plan="BASIC")
    plan = await session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == "BASIC"))
    before = dict(plan.features or {})
    plan.features = {**before, "first_month_refund": True}
    await session.commit()
    try:
        assert (await TaxEngine(session, brand.id).profile()).enabled is False
    finally:
        plan.features = before
        await session.commit()
