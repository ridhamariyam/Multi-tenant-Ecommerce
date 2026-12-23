"""When a store's own domain runs out, and reminding its owner to renew it.

The date comes from the domain registry's public records (RDAP, the official successor
of WHOIS; IANA lists each ending's server). Where that doesn't work the team types it in.
It is looked at again weekly and just before each reminder, so nobody who has renewed is
reminded. The client renews with their own domain company: Ecommee never does, and an
expired domain never affects the store's name.ecommee.online address.
"""

from __future__ import annotations

import logging
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import flags
from app.stores.models import Store
from app.tenants.models import TenantDomain

log = logging.getLogger(__name__)

IANA = "https://data.iana.org/rdap/dns.json"
REMIND_DAYS = (30, 7, 1, 0)  # days before it expires
TEAM_DAYS = 7
STOP_AFTER = 30  # days after it expired
EVERY = timedelta(days=7)
SHARED_ENDINGS = {"co", "com", "net", "org", "gen", "firm", "ind", "ac", "edu", "gov", "res", "nic"}  # as in name.co.in
RDAP, TEAM = "rdap", "team"
_servers: tuple[float, dict[str, str]] = (0.0, {})


def on() -> bool:
    return flags.enabled(flags.PlatformFlag.DOMAIN_REMINDERS)


async def _get(url: str) -> dict[str, Any] | None:
    async with httpx.AsyncClient(timeout=10, headers={"Accept": "application/rdap+json, application/json"}) as client:
        response = await client.get(url)
    return response.json() if response.status_code == 200 else None


async def _server(ending: str) -> str | None:
    global _servers
    if time.monotonic() - _servers[0] > 86400 or not _servers[1]:
        found = await _get(IANA)
        table = {tld: urls[0] for tlds, urls in (found or {}).get("services", []) for tld in tlds if urls and urls[0].startswith("https://")}
        if table:
            _servers = (time.monotonic(), table)
    return _servers[1].get(ending)


def candidates(domain: str) -> list[str]:
    """The names it could be registered as: shop.example.co.in, then example.co.in."""
    parts = domain.lower().strip(".").split(".")
    names = [parts[i:] for i in range(len(parts) - 1)]
    return [".".join(n) for n in names if not (len(n) == 2 and len(n[1]) == 2 and n[0] in SHARED_ENDINGS)]


async def look_up(domain: str) -> datetime | None:
    """The registry's expiry date, or None when it can't say."""
    try:
        server = await _server(domain.rsplit(".", 1)[-1])
        if server is None:
            return None
        for name in candidates(domain):
            found = await _get(f"{server.rstrip('/')}/domain/{name}")
            for event in (found or {}).get("events", []):
                if event.get("eventAction") == "expiration":
                    when = datetime.fromisoformat(str(event["eventDate"]).replace("Z", "+00:00"))
                    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
        log.info("domain expiry lookup failed", extra={"reason": type(exc).__name__})
    return None


async def refresh(domain: TenantDomain, now: datetime) -> None:
    """Look the date up again. A lookup that fails keeps the date we have."""
    found = await look_up(domain.domain)
    if found is not None:
        domain.expires_at, domain.expiry_source = found, RDAP
    domain.expiry_checked_at = now


def set_by_team(domain: TenantDomain, day: date | None) -> None:
    domain.expires_at = datetime(day.year, day.month, day.day, 6, 30, tzinfo=timezone.utc) if day else None  # noon in India
    domain.expiry_source = TEAM if day else None


def days_left(domain: TenantDomain, now: datetime) -> int | None:
    from app.lifecycle.service import IST

    return (domain.expires_at.astimezone(IST).date() - now.astimezone(IST).date()).days if domain.expires_at else None


def _day(when: datetime) -> str:
    from app.lifecycle.service import IST

    local = when.astimezone(IST)
    return f"{local.day} {local:%B %Y}"


def notice(domain: TenantDomain, address: str, now: datetime | None = None) -> tuple[str, str] | None:
    """(headline, what to do) while there is something to say: from 30 days before."""
    left = days_left(domain, now or datetime.now(timezone.utc))
    if not on() or domain.verified_at is None or left is None or left > REMIND_DAYS[0]:
        return None
    renew = "Renew it with the company you bought it from. Ecommee doesn't sell or renew domains."
    if left < 0:
        return (f"{domain.domain} expired on {_day(domain.expires_at)}",
                f"Your store still works at {address}. Please share that address until you renew. {renew}")  # fmt: skip
    when = "today" if left == 0 else "tomorrow" if left == 1 else f"in {left} days"
    return (f"{domain.domain} expires {when}",
            f"It runs out on {_day(domain.expires_at)}. {renew} If it does run out, your store keeps working at {address}.")  # fmt: skip


async def notices(session: AsyncSession, tenant_id: uuid.UUID) -> list[dict[str, str]]:
    """For the owner's dashboard."""
    from app.stores.service import store_url

    if not on():
        return []
    store = await session.scalar(select(Store).where(Store.tenant_id == tenant_id))
    rows = (await session.scalars(select(TenantDomain).where(TenantDomain.tenant_id == tenant_id).order_by(TenantDomain.domain))).all()
    found = [notice(d, store_url(store)) for d in rows] if store else []
    return [{"title": n[0], "text": n[1]} for n in found if n]


async def sweep(session: AsyncSession, now: datetime | None = None) -> dict[str, int]:
    """Weekly dates, reminders to owners and the team's inbox item. Safe to repeat. Commits."""
    from app.subscriptions.models import BrandSubscription
    from app.tenants.models import Tenant

    now = now or datetime.now(timezone.utc)
    out = {"checked": 0, "reminded": 0, "failed": 0}
    if not on():
        return out
    ids = (await session.scalars(
        select(TenantDomain.id)
        .join(BrandSubscription, BrandSubscription.tenant_id == TenantDomain.tenant_id)
        .join(Tenant, Tenant.id == TenantDomain.tenant_id)
        .where(TenantDomain.verified_at.is_not(None), BrandSubscription.billing_exempt.is_(False), Tenant.closed_at.is_(None))
    )).all()  # fmt: skip
    for domain_id in ids:
        try:
            await _one(session, domain_id, now, out)
            await session.commit()
        except Exception:  # noqa: BLE001 - one domain must not stop the others
            await session.rollback()
            out["failed"] += 1
            log.exception("domain expiry failed", extra={"domain": str(domain_id)})
    return out


async def _one(session: AsyncSession, domain_id: uuid.UUID, now: datetime, out: dict[str, int]) -> None:
    from app.notifications.client_notices import domain_expiring
    from app.notifications.models import OutboxEmail

    domain = await session.get(TenantDomain, domain_id, populate_existing=True)
    if domain is None:
        return
    if domain.expiry_checked_at is None or domain.expiry_checked_at < now - EVERY:
        await refresh(domain, now)
        out["checked"] += 1
    for fresh in (False, True):
        left = days_left(domain, now)
        if left is None or left > REMIND_DAYS[0] or left < -STOP_AFTER:
            return
        mark = min(d for d in REMIND_DAYS if d >= max(left, 0))
        key = f"domain-expiry:{domain.id}:{domain.expires_at:%Y-%m-%d}:{mark}"
        if await session.scalar(select(OutboxEmail.id).where(OutboxEmail.dedupe_key == key)):
            break
        if not fresh and domain.expiry_checked_at < now - timedelta(hours=20):  # about to remind: have they renewed since?
            await refresh(domain, now)
            continue
        store = await session.scalar(select(Store).where(Store.tenant_id == domain.tenant_id))
        out["reminded"] += await domain_expiring(session, domain, store, key, now)
        await _whatsapp(session, domain, store, key, now)
        break
    if days_left(domain, now) <= TEAM_DAYS:
        await _tell_team(session, domain)


async def _whatsapp(session: AsyncSession, domain: TenantDomain, store: Store | None, key: str, now: datetime) -> None:
    """Pro owners are told on WhatsApp too, free to them; Basic owners never are."""
    from app.stores.service import store_url
    from app.whatsapp import service as whatsapp
    from app.whatsapp.models import PLATFORM
    from app.whatsapp.summary import owner_phone
    from app.whatsapp.templates import DOMAIN_EXPIRY

    said = notice(domain, store_url(store), now) if store is not None else None
    if said is not None and await whatsapp.allowed(session, domain.tenant_id):
        await whatsapp.enqueue(
            session, domain.tenant_id, template=DOMAIN_EXPIRY, kind=PLATFORM, to=await owner_phone(session, domain.tenant_id),
            params=list(said), key=key, now=now,
        )  # fmt: skip


async def _tell_team(session: AsyncSession, domain: TenantDomain) -> None:
    from app.lifecycle.models import NOTE_DOMAIN_EXPIRY
    from app.lifecycle.service import notify
    from app.tenants.models import Tenant

    name = await session.scalar(select(Tenant.name).where(Tenant.id == domain.tenant_id))
    await notify(
        session, NOTE_DOMAIN_EXPIRY, domain.tenant_id, f"{name}: {domain.domain} expires on {_day(domain.expires_at)}",
        "The owner has been reminded by email. They renew it with their own domain company. If they already have, correct the date on their page.",
        key=f"domain-expiry:{domain.id}:{domain.expires_at:%Y-%m-%d}",
    )  # fmt: skip
