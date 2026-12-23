"""Emails from the platform (Ecommee) to a brand's owner: pack receipts, renewal
reminders, quota warnings. Queued in the outbox inside the caller's transaction."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.notifications import email


def rupees(paise: int) -> str:
    whole, part = divmod(int(paise), 100)
    return f"₹{whole:,}.{part:02d}"


async def owner_address(session: AsyncSession, tenant_id: uuid.UUID) -> tuple[str | None, str]:
    """The brand owner's merchant email, and the brand's name. No address once the client is closed."""
    from app.brands.models import BrandMember
    from app.merchants.models import MerchantAccount
    from app.tenants.models import Tenant

    tenant = await session.get(Tenant, tenant_id)
    if tenant is not None and tenant.closed_at is not None:
        return None, tenant.name
    owner = await session.scalar(
        select(MerchantAccount.email)
        .join(BrandMember, BrandMember.account_id == MerchantAccount.id)
        .where(BrandMember.tenant_id == tenant_id, BrandMember.role == "OWNER")
    )
    to = owner or (tenant.contact_email if tenant else None)
    if to and to.strip().lower().endswith(".invalid"):  # e.g. the demo store's owner: nobody reads it
        to = None
    return to, (tenant.name if tenant else "your brand")


async def pack_receipt(session: AsyncSession, order, pack: dict, payment_id: str) -> None:
    to, brand = await owner_address(session, order.tenant_id)
    if not to:
        return
    paragraphs = [
        f"Thanks for your purchase for {brand}.",
        f"Pack: {pack['label']}. Amount paid: {rupees(order.amount)}. Payment reference: {payment_id}.",
        "The credits are added to your account now and never expire; your monthly allowance is used first.",
    ]
    await email.enqueue(
        session, kind="pack-receipt", dedupe_key=f"pack-receipt:{payment_id}", to=to,
        subject=f"Receipt: {pack['label']} for {brand}", text="\n\n".join(paragraphs),
        html_body=email.ecommee_html("Pack receipt", paragraphs, ("Open Plan & billing", f"{get_settings().console_base_url}/billing")),
        tenant_id=order.tenant_id,
    )  # fmt: skip


async def quota_warnings(session: AsyncSession, tenant_id: uuid.UUID, kind: str) -> None:
    """Warn the owner once per month when a metered allowance reaches 80% and 100%. Commits."""
    from app.subscriptions.entitlements import current_period_key, get_entitlements
    from app.subscriptions.metering import KINDS, LABELS, used_this_period

    ent = await get_entitlements(session, tenant_id)
    allowance = ent.limit(KINDS[kind])
    if not allowance:  # unlimited, or nothing to warn about (trial / no allowance)
        return
    used = (await used_this_period(session, tenant_id)).get(kind, 0)
    period = current_period_key()
    to, brand = await owner_address(session, tenant_id)
    if not to:
        return
    for threshold in (80, 100):
        if used * 100 < allowance * threshold:
            continue
        what = LABELS[kind]
        if threshold == 100:
            headline = f"{brand} has used all of this month's {what}"
            detail = f"You've used {used:,} of {allowance:,} {what}. Buy a pack or upgrade so nothing stops; packs never expire."
        else:
            headline = f"{brand} has used 80% of this month's {what}"
            detail = f"You've used {used:,} of {allowance:,} {what} this month."
        paragraphs = [detail, "Your allowance starts again on the 1st of next month."]
        await email.enqueue(
            session, kind=f"quota-{threshold}", dedupe_key=f"quota:{tenant_id}:{kind}:{period}:{threshold}", to=to,
            subject=headline, text="\n\n".join([headline, *paragraphs]),
            html_body=email.ecommee_html(headline, paragraphs, ("See usage", f"{get_settings().console_base_url}/billing")),
            tenant_id=tenant_id,
        )  # fmt: skip
    await session.commit()
