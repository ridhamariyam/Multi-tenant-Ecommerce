"""GST registered (user, 2026-12-18): a per-store switch, off by default, on every plan.

Off: no GST at checkout, no HSN codes needed, nothing about tax on the setup
checklist. On: GST is added and every item needs an HSN code.
"""

from __future__ import annotations

from sqlalchemy import select

from app.pricing.models import GstSettings
from app.pricing.tax_engine import TaxEngine
from app.stores.setup import checklist
from app.tenants.models import Tenant


async def test_a_new_store_is_not_gst_registered(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("new@gst-switch.example.com"), "New GST Store", plan="BASIC")

    assert (await TaxEngine(session, brand.id).profile()).enabled is False
    keys = {item.key for item in await checklist(session, await session.get(Tenant, brand.id))}
    assert not {"gst", "tax_rates", "charges_tax"} & keys


async def test_switching_gst_on_charges_it_on_any_plan(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("on@gst-switch.example.com"), "On GST Store", plan="BASIC")
    row = await session.scalar(select(GstSettings).where(GstSettings.tenant_id == brand.id))
    row.gst_enabled = True
    await session.commit()

    assert (await TaxEngine(session, brand.id).profile()).enabled is True
    keys = {item.key for item in await checklist(session, await session.get(Tenant, brand.id))}
    assert {"gst", "tax_rates", "charges_tax"} <= keys


async def test_a_new_store_on_any_plan_starts_with_gst_off(session, make_merchant, make_brand):
    brand = await make_brand(await make_merchant("row@gst-switch.example.com"), "Row GST Store", plan="GROWTH")

    row = await session.scalar(select(GstSettings).where(GstSettings.tenant_id == brand.id))
    assert row.gst_enabled is False
    assert (await TaxEngine(session, brand.id).profile()).enabled is False
