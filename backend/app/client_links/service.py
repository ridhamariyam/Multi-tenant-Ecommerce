"""Create a client and send them a private link.

A super admin may always do this; a partner or salesperson only once the team
has switched it on for them. They choose a plan and options but never a price:
every total comes from prices.quote.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import quote as url_quote

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.client_links import policies, prices, register
from app.client_links.models import (
    ASKED,
    DECLINED,
    ME,
    PARTNER,
    QUESTION,
    QUOTED,
    SALESPERSON,
    ClientLink,
    CustomRequest,
)
from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError, ValidationError

LINK_DAYS = 7
QUOTE_DAYS = 15
STEPS = ("shop", "look", "catalogue", "delivery")


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Creator:
    """Who is making the link. partner/salesperson see and manage only their own."""

    kind: str
    label: str  # kept on the link: an email address
    person_id: uuid.UUID | None = None


def mobile(value: str) -> str:
    """An Indian mobile number as 91XXXXXXXXXX (what WhatsApp links need)."""
    digits = "".join(ch for ch in value if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in "6789":
        raise ValidationError("Enter a 10-digit Indian mobile number.", details=[{"field": "whatsapp", "message": "Invalid number"}])
    return f"91{digits}"


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def link_url(row: ClientLink) -> str | None:
    from app.core.secret_box import SecretUnreadable, decrypt

    try:
        return f"{get_settings().console_base_url}/join/{decrypt(row.token_encrypted)}"
    except SecretUnreadable:
        return None


def status(row: ClientLink) -> str:
    """How far the client has got: not_sent, sent, opened, details, paid."""
    if row.paid_at:
        return "paid"
    if row.details_at:
        return "details"
    if row.opened_at:
        return "opened"
    return "sent" if row.sent_at else "not_sent"


def state(row: ClientLink) -> str:
    """Whether the link still works: active, expired, cancelled or paid. (A quote's link never outlives the quote.)"""
    if row.paid_at:
        return "paid"
    if row.cancelled_at:
        return "cancelled"
    return "expired" if row.expires_at <= _now() else "active"


def whatsapp_url(row: ClientLink) -> str | None:
    """Opens WhatsApp on the client's chat with the message typed in. Nothing is sent until the person presses send."""
    from app.lifecycle.service import IST

    url = link_url(row)
    if url is None or state(row) != "active":
        return None
    until = row.expires_at.astimezone(IST)
    message = (
        f"Hi {row.client_name}, here is your private Ecommee link to set up {row.shop_name}.\n\n{url}\n\n"
        f"Please open it and add your shop details. It works until {until.day} {until:%B %Y}."
    )
    return f"https://wa.me/{row.whatsapp}?text={url_quote(message, safe='')}"


async def duplicates(session: AsyncSession, *, whatsapp: str, email: str | None, names: bool, skip: uuid.UUID | None = None) -> list[str]:
    """Plain warnings when the number or email already has a store or a working link. names=False hides whose it is."""
    from app.brands.constants import MemberStatus
    from app.brands.models import BrandMember
    from app.merchants.models import MerchantAccount
    from app.tenants.models import Tenant

    last10 = whatsapp[-10:]
    phone_match = func.right(func.regexp_replace(func.coalesce(MerchantAccount.phone, ""), r"\D", "", "g"), 10) == last10
    match = or_(phone_match, func.lower(MerchantAccount.email) == email) if email else phone_match
    stores = (
        await session.execute(
            select(Tenant.name, phone_match.label("by_phone"))
            .join(BrandMember, BrandMember.tenant_id == Tenant.id)
            .join(MerchantAccount, MerchantAccount.id == BrandMember.account_id)
            .where(BrandMember.role == "OWNER", BrandMember.status == MemberStatus.ACTIVE.value, match)
            .order_by(Tenant.name)
            .limit(5)
        )
    ).all()
    out = []
    for store, by_phone in stores:
        what = "phone number" if by_phone else "email"
        out.append(f"This {what} already has a store: {store}." if names else f"This {what} already has a store with Ecommee.")
    same = ClientLink.whatsapp == whatsapp
    if email:
        same = or_(same, ClientLink.email == email)
    query = select(ClientLink.shop_name).where(
        same, ClientLink.cancelled_at.is_(None), ClientLink.paid_at.is_(None), ClientLink.expires_at > _now()
    )
    if skip:
        query = query.where(ClientLink.id != skip)
    for shop in (await session.scalars(query.limit(5))).all():
        out.append(f"There is already a working link for this client: {shop}." if names else "There is already a working link for this client.")
    return list(dict.fromkeys(out))


async def _finder(session: AsyncSession, creator: Creator, found_by: str, person_id: uuid.UUID | None) -> tuple[str, str | None, dict]:
    """Who found the client. A partner or salesperson is always the finder of their own clients."""
    from app.lifecycle.models import Salesperson
    from app.partners.models import Partner

    if creator.kind != ME:
        found_by, person_id = creator.kind, creator.person_id
    if found_by == ME:
        return ME, None, {}
    if found_by == PARTNER:
        partner = await session.get(Partner, person_id) if person_id else None
        if partner is None or partner.status != "active":
            raise ValidationError("Choose an active partner.", details=[{"field": "person_id", "message": "Not active"}])
        return PARTNER, partner.name, {"partner_id": partner.id}
    if found_by == SALESPERSON:
        person = await session.get(Salesperson, person_id) if person_id else None
        if person is None or not person.is_active:
            raise ValidationError("Choose an active salesperson.", details=[{"field": "person_id", "message": "Not active"}])
        return SALESPERSON, person.name, {"salesperson_id": person.id}
    raise ValidationError("Choose who found this client.", details=[{"field": "found_by", "message": "Unknown"}])


async def create(
    session: AsyncSession, creator: Creator, *, client_name: str, shop_name: str, whatsapp: str, email: str | None, plan_code: str,
    billing_period: str, level: str, own_domain: bool, found_by: str, person_id: uuid.UUID | None, confirm_duplicate: bool,
    custom_request_id: uuid.UUID | None = None, extras: dict[str, int] | None = None,
) -> ClientLink:
    from app.core.secret_box import encrypt

    client_name, shop_name = client_name.strip(), shop_name.strip()
    if not client_name or not shop_name:
        raise ValidationError("Enter the client's name and shop name.")
    number, email = mobile(whatsapp), (email or "").strip().lower() or None
    custom = None
    if custom_request_id is not None:
        custom = await get_request(session, creator, custom_request_id)
        require_quote(custom)
        plan_code, level = "CUSTOM", prices.DEFAULT
        if creator.kind == ME:  # the person who asked for the price found the client
            found_by, person_id = _asker(custom)
    elif plan_code not in prices.PLANS:
        raise ValidationError("Choose Basic or Pro, or start from a quote.")
    await prices.quote(session, plan_code=plan_code, billing_period=billing_period, level=level, own_domain=own_domain, custom=custom, extras=extras)
    finder, finder_name, person = await _finder(session, creator, found_by, person_id)
    if not confirm_duplicate:
        warnings = await duplicates(session, whatsapp=number, email=email, names=creator.kind == ME)
        if warnings:
            raise ConflictError(" ".join(warnings), details=[{"reason": "duplicate_client", "message": w} for w in warnings])
    token = secrets.token_urlsafe(32)
    row = ClientLink(
        token_hash=_hash(token), token_encrypted=encrypt(token), client_name=client_name, shop_name=shop_name, whatsapp=number, email=email,
        plan_code=plan_code, billing_period=billing_period, level=level, own_domain=own_domain, found_by=finder, custom_request_id=custom_request_id,
        found_by_name=finder_name, created_by=creator.label, expires_at=_until(custom), answers={}, extras={k: n for k, n in (extras or {}).items() if n > 0}, **person,
    )  # fmt: skip
    session.add(row)
    await session.flush()
    return row


def _until(custom: CustomRequest | None) -> datetime:
    days = _now() + timedelta(days=LINK_DAYS)
    return min(days, custom.valid_until) if custom is not None else days


def _own(query, creator: Creator, model=ClientLink):
    if creator.kind == PARTNER:
        return query.where(model.partner_id == creator.person_id)
    if creator.kind == SALESPERSON:
        return query.where(model.salesperson_id == creator.person_id)
    return query


async def listing(session: AsyncSession, creator: Creator) -> list[ClientLink]:
    return list((await session.scalars(_own(select(ClientLink), creator).order_by(ClientLink.created_at.desc()).limit(500))).all())


async def get(session: AsyncSession, creator: Creator, link_id: uuid.UUID) -> ClientLink:
    row = await session.scalar(_own(select(ClientLink).where(ClientLink.id == link_id), creator).with_for_update())
    if row is None:
        raise NotFoundError("Client link not found")
    return row


async def mark_sent(row: ClientLink) -> None:
    if state(row) != "active":
        raise ConflictError("This link no longer works. Renew it first.")
    row.sent_at = row.sent_at or _now()


async def renew(session: AsyncSession, row: ClientLink) -> None:
    """Seven more days on the same link, so the message the client already has works again."""
    if row.paid_at:
        raise ConflictError("This client has already paid.")
    custom = await custom_of(session, row)
    if custom is not None:
        require_quote(custom)
    row.expires_at, row.cancelled_at, row.renewal_asked_at = _until(custom), None, None


async def cancel(row: ClientLink) -> None:
    if row.paid_at:
        raise ConflictError("This client has already paid, so the link can't be cancelled.")
    row.cancelled_at = row.cancelled_at or _now()


# ------------------------------------------------------------ the client


async def by_token(session: AsyncSession, token: str) -> ClientLink:
    row = await session.scalar(select(ClientLink).where(ClientLink.token_hash == _hash(token)).with_for_update())
    if row is None:
        raise NotFoundError("This link isn't valid. Check that you copied all of it, or ask the person who sent it.")
    return row


async def ask_for_new(session: AsyncSession, row: ClientLink) -> None:
    """The client asks for a new link: one item in the team's inbox for each time the link ran out."""
    from app.lifecycle.models import NOTE_CLIENT_LINK
    from app.lifecycle.service import notify

    if state(row) not in ("expired", "cancelled"):
        raise ConflictError("Your link still works.")
    if row.renewal_asked_at is not None:
        return
    row.renewal_asked_at = _now()
    sender = f" Found by {row.found_by_name}." if row.found_by_name else ""
    await notify(
        session, NOTE_CLIENT_LINK, None, f"{row.shop_name}: asked for a new link",
        f"{row.client_name} (+{row.whatsapp}) opened a link that no longer works and asked for a new one.{sender} Renew it under Client links.",
        key=f"client-link-renew:{row.id}:{row.expires_at.isoformat()}",
    )  # fmt: skip


# ------------------------------------------ the client's details and payment


async def custom_of(session: AsyncSession, row: ClientLink) -> CustomRequest | None:
    return await session.get(CustomRequest, row.custom_request_id) if row.custom_request_id else None


async def quote_of(session: AsyncSession, row: ClientLink) -> prices.ClientQuote:
    return await prices.quote(
        session, plan_code=row.plan_code, billing_period=row.billing_period, level=row.level, own_domain=row.own_domain, custom=await custom_of(session, row),
        extras=row.extras,
    )


def _missing_steps(row: ClientLink) -> list[str]:
    from app.onboarding import rules

    return rules.missing(row.answers or {}, "BASIC" if row.plan_code == "BASIC" else "PRO")  # a Custom store gets Pro's product count


def missing(row: ClientLink) -> list[str]:
    """What the client still has to fill in: the public sign-up's own rules, and an email to sign in with."""
    return _missing_steps(row) if row.email else ["You: enter your email", *_missing_steps(row)]


def require_active(row: ClientLink) -> None:
    if state(row) != "active":
        raise ConflictError("This link no longer works. Open it again to see what to do.")


async def save(
    session: AsyncSession, row: ClientLink, *, answers: dict, client_name: str | None, email: str | None, level: str | None, own_domain: bool | None
) -> None:
    """Autosave: each step given replaces that step. The plan and prices are never the client's to send."""
    require_active(row)
    if set(answers) - set(STEPS):
        raise ValidationError("Unknown details.")
    row.answers = {**(row.answers or {}), **answers}
    row.client_name = (client_name or "").strip() or row.client_name
    row.email = (email or "").strip().lower() or row.email
    if level is not None and row.custom_request_id is None:
        if level not in prices.LEVELS:
            raise ValidationError("Choose one of the template levels.")
        row.level = level
    if own_domain is not None:
        row.own_domain = own_domain
    if not missing(row):
        row.details_at = row.details_at or _now()


async def pay(session: AsyncSession, row: ClientLink, accepted: dict[str, str]) -> dict:
    """Save what they accepted and give the Razorpay order for the total on the review page. Commits.

    Nobody is registered here: only once Razorpay's webhook says the money arrived.
    """
    from app.charges.service import CLIENT_LINK, start

    if row.paid_at:
        raise ConflictError("Your payment is already received.")
    require_active(row)
    gaps = missing(row)
    if gaps:
        raise ValidationError("Some details are missing: " + "; ".join(gaps) + ".")
    if accepted != policies.VERSIONS:
        raise ConflictError("Our policies have changed. Please read them again before you pay.")
    if row.accepted_policies != accepted or row.accepted_at is None:
        row.accepted_policies, row.accepted_at = dict(accepted), _now()
    custom = await custom_of(session, row)
    quote = await quote_of(session, row)
    return await start(
        session, purpose=CLIENT_LINK, link_id=row.id, amount=quote.total, tax=quote.tax, details=register.snapshot(quote, custom),
        label=f"{row.shop_name}: {quote.plan_name}",
    )  # fmt: skip


# --------------------------------------------------- Custom: ask, and quote


def _asker(row: CustomRequest) -> tuple[str, uuid.UUID | None]:
    if row.partner_id:
        return PARTNER, row.partner_id
    return (SALESPERSON, row.salesperson_id) if row.salesperson_id else (ME, None)


def quote_state(row: CustomRequest) -> str:
    """asked, question, quoted, expired or declined."""
    if row.status == QUOTED and row.valid_until <= _now():
        return "expired"
    return row.status.lower()


def require_quote(row: CustomRequest | None) -> None:
    if row is None or quote_state(row) != "quoted":
        raise ConflictError("This quote has run out or isn't set. Set the price again first.")


async def ask_price(session: AsyncSession, creator: Creator, **fields) -> CustomRequest:
    from app.lifecycle.models import NOTE_CUSTOM_REQUEST
    from app.lifecycle.service import notify

    person = {"partner_id": creator.person_id} if creator.kind == PARTNER else {"salesperson_id": creator.person_id} if creator.kind == SALESPERSON else {}
    row = CustomRequest(asked_by=creator.label, status=ASKED, **person, **{k: (v or "").strip() or None for k, v in fields.items()})
    session.add(row)
    await session.flush()
    if creator.kind != ME:
        await notify(session, NOTE_CUSTOM_REQUEST, None, f"{row.client_name}: price wanted", f"{row.need}\n\nAsked by {creator.label}. Answer it under Client links.", key=f"custom:{row.id}")  # fmt: skip
    return row


async def requests(session: AsyncSession, creator: Creator) -> list[CustomRequest]:
    query = _own(select(CustomRequest), creator, CustomRequest).order_by(CustomRequest.created_at.desc()).limit(200)
    return list((await session.scalars(query)).all())


async def get_request(session: AsyncSession, creator: Creator, request_id: uuid.UUID) -> CustomRequest:
    row = await session.scalar(_own(select(CustomRequest).where(CustomRequest.id == request_id), creator, CustomRequest).with_for_update())
    if row is None:
        raise NotFoundError("Request not found")
    return row


async def answer(session: AsyncSession, creator: Creator, row: CustomRequest, text: str) -> None:
    from app.lifecycle.models import NOTE_CUSTOM_REQUEST
    from app.lifecycle.service import notify

    if row.status != QUESTION:
        raise ConflictError("There is no question to answer.")
    row.answer, row.status = text.strip(), ASKED
    await notify(session, NOTE_CUSTOM_REQUEST, None, f"{row.client_name}: question answered", f"You asked: {row.question}\n\nAnswer: {row.answer}", key=f"custom:{row.id}:{_now().isoformat()}")  # fmt: skip


async def respond(row: CustomRequest, *, question: str | None = None, decline: str | None = None) -> None:
    """The team asks something, or says no with a reason."""
    row.status, row.question = (QUESTION, question.strip()) if question else (DECLINED, (decline or "").strip() or None)
    if question:
        row.answer = None


async def set_quote(
    row: CustomRequest, creator: Creator, *, setup_price: int, upfront_price: int, monthly_price: int | None, yearly_price: int | None,
    days: int, included: str, not_included: str,
) -> None:  # fmt: skip
    if upfront_price > setup_price:
        raise ValidationError("The part paid upfront can't be more than the setup price.", details=[{"field": "upfront_price", "message": "Too much"}])
    if not monthly_price and not yearly_price:
        raise ValidationError("Set a monthly or a yearly price.", details=[{"field": "monthly_price", "message": "Missing"}])
    row.setup_price, row.upfront_price, row.monthly_price, row.yearly_price = setup_price, upfront_price, monthly_price or None, yearly_price or None
    row.days, row.included, row.not_included = days, included.strip(), not_included.strip()
    row.status, row.quoted_by, row.valid_until = QUOTED, creator.label, _now() + timedelta(days=QUOTE_DAYS)


# ------------------------------------------------- one finder per client


async def refuse_second_finder(session: AsyncSession, tenant_id: uuid.UUID, *, adding: str) -> None:
    """A store has a partner or a salesperson, never both, so only one person can earn for it."""
    from app.lifecycle.models import StoreSetup
    from app.partners.models import CustomerAttribution

    if adding == SALESPERSON:
        if await session.scalar(
            select(CustomerAttribution.id).where(CustomerAttribution.tenant_id == tenant_id, CustomerAttribution.status != "void")
        ):
            raise ConflictError("This client was brought by a partner, so it can't also have a salesperson.")
    elif await session.scalar(select(StoreSetup.id).where(StoreSetup.tenant_id == tenant_id, StoreSetup.salesperson_id.is_not(None))):
        raise ConflictError("This client already has a salesperson, so it can't also have a partner.")


def require_allowed(allowed: bool) -> None:
    if not allowed:
        raise PermissionDeniedError("Creating client links isn't switched on for you. Ask the Ecommee team.")
