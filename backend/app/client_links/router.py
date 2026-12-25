"""Client links: the team's, a partner's and a salesperson's API, and the public page behind a link.

Every route is 403 while FEATURE_CLIENT_LINKS is off.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.brands.schemas import LowerEmail
from app.client_links import policies, prices, service
from app.client_links.models import ME, PARTNER, SALESPERSON, ClientLink, CustomRequest
from app.client_links.service import Creator
from app.core import flags, rate_limit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError, ValidationError
from app.core.request_context import client_ip
from app.core.responses import ApiResponse, ok
from app.lifecycle.models import Salesperson
from app.merchants.dependencies import CurrentAccount, PlatformAdmin
from app.onboarding import rules
from app.partners.models import Partner
from app.partners.router import CurrentPartner
from app.subscriptions.audit import record_platform_event
from app.subscriptions.constants import PLAN_SETUP_DAYS
from app.subscriptions.extras import offered
from app.subscriptions.extras import price as extra_price

GATE = [flags.flag_required(flags.PlatformFlag.CLIENT_LINKS)]
router = APIRouter(prefix="/platform/admin/client-links", tags=["Client Links"], dependencies=GATE)
public_router = APIRouter(prefix="/client-links", tags=["Client Links"], dependencies=GATE)


class LineRead(BaseModel):
    label: str
    amount: int


class QuoteRead(BaseModel):
    plan_code: str
    plan_name: str
    billing_period: str
    level: str
    own_domain: bool
    extras: dict[str, int] = {}
    lines: list[LineRead]
    tax: int
    total: int
    then: int
    due_before_live: int
    currency: str


def _quote(q: prices.ClientQuote) -> QuoteRead:
    fields = {k: v for k, v in q.__dict__.items() if k in QuoteRead.model_fields}
    return QuoteRead(**{**fields, "lines": [LineRead(label=line.label, amount=line.amount) for line in q.lines]})


class Choice(BaseModel):
    """What the client will pay for. There is no price field: the server works it out."""

    model_config = {"extra": "forbid"}

    plan_code: Literal["BASIC", "PRO"]
    billing_period: Literal["monthly", "yearly"] = "monthly"
    level: str = Field(default=prices.DEFAULT, max_length=30)
    own_domain: bool = False
    extras: dict[str, int] = Field(default_factory=dict, max_length=10)


class QuoteBody(Choice):
    plan_code: Literal["BASIC", "PRO", "CUSTOM"]
    custom_request_id: UUID | None = None


class LinkCreate(Choice):
    plan_code: Literal["BASIC", "PRO", "CUSTOM"]
    custom_request_id: UUID | None = None  # a Custom link is always for a quote the team set
    client_name: str = Field(min_length=1, max_length=150)
    shop_name: str = Field(min_length=1, max_length=150)
    whatsapp: str = Field(min_length=10, max_length=20)
    email: LowerEmail | None = None
    # Super admin only: a partner's or salesperson's own clients are always theirs.
    found_by: Literal["me", "partner", "salesperson"] = "me"
    person_id: UUID | None = None
    confirm_duplicate: bool = False


class LinkRead(BaseModel):
    id: UUID
    client_name: str
    shop_name: str
    whatsapp: str
    email: str | None
    status: str
    state: str
    url: str | None
    whatsapp_url: str | None
    found_by: str
    found_by_name: str | None
    # Clients found by someone earn nothing automatically until the new amounts are set.
    commission: str | None
    created_at: datetime
    expires_at: datetime
    renewal_asked_at: datetime | None
    accepted_at: datetime | None
    accepted_policies: dict[str, str] | None
    tenant_id: UUID | None
    quote: QuoteRead | None  # None: a Custom quote that has since changed and no longer fits


class LevelChoice(BaseModel):
    key: str
    name: str
    description: str
    amount: int


class ExtraChoice(BaseModel):
    key: str
    name: str
    description: str
    most: int


class CustomSize(BaseModel):
    key: str
    name: str
    starts_from: bool
    build: int
    plan_monthly: int
    plan_yearly: int
    software_monthly: int
    software_yearly: int


class Options(BaseModel):
    levels: list[LevelChoice]
    included: dict[str, list[str]] = {}  # what each plan includes, and what Custom means
    custom_sizes: list[CustomSize] = []  # empty while Custom prices are switched off
    extras: dict[str, list[ExtraChoice]] = {}  # by plan; empty while extras are off
    extra_price: dict[str, int] = {}  # each, by billing period


async def _link(session: AsyncSession, row: ClientLink) -> LinkRead:
    try:
        q = _quote(await service.quote_of(session, row))
    except ValidationError:
        q = None
    return LinkRead(
        id=row.id, client_name=row.client_name, shop_name=row.shop_name, whatsapp=row.whatsapp, email=row.email, status=service.status(row),
        state=service.state(row), url=service.link_url(row), whatsapp_url=service.whatsapp_url(row), found_by=row.found_by,
        found_by_name=row.found_by_name, commission="Commission to be decided" if row.found_by != ME else None, created_at=row.created_at,
        expires_at=row.expires_at, renewal_asked_at=row.renewal_asked_at, accepted_at=row.accepted_at, accepted_policies=row.accepted_policies,
        tenant_id=row.tenant_id, quote=q,
    )  # fmt: skip


async def _options(session: AsyncSession) -> Options:
    return Options(levels=[
        LevelChoice(key=key, name=prices.LEVELS[key][0], description=prices.LEVELS[key][1], amount=amount) for key, amount in await prices.levels(session)
    ], extras={
        plan: [ExtraChoice(key=k, name=e.name, description=e.text, most=1 if plan == "BASIC" else e.most) for k, e in offered(plan).items()] for plan in prices.PLANS
    }, extra_price={period: await extra_price(session, period) for period in ("monthly", "yearly")},
    included={**{plan: await _included(session, plan) for plan in prices.PLANS}, "CUSTOM": prices.CUSTOM_INCLUDED},
    custom_sizes=[CustomSize(**size) for size in await prices.custom_sizes(session)])  # fmt: skip


# ----------------------------------------------- who is making the link


async def _admin(admin: PlatformAdmin) -> Creator:
    return Creator(ME, admin.email)


async def _partner(partner: CurrentPartner) -> Creator:
    service.require_allowed(partner.can_create_links and partner.status == "active")
    return Creator(PARTNER, partner.email, partner.id)


async def _salesperson(account: CurrentAccount, session: AsyncSession = Depends(get_db)) -> Creator:
    person = await session.scalar(select(Salesperson).where(Salesperson.account_id == account.id))
    service.require_allowed(person is not None and person.is_active and person.can_create_links)
    return Creator(SALESPERSON, account.email, person.id)


def _routes(target: APIRouter, who) -> None:
    """The same routes for the team, a partner and a salesperson: only the creator differs."""

    async def audit(session, by: Creator, row: ClientLink, action: str, summary: str, request: Request) -> None:
        await record_platform_event(
            session, by.label, f"client_link.{action}", "client_link", str(row.id), f"{row.shop_name}: {summary}",
            {"plan": row.plan_code, "period": row.billing_period, "level": row.level, "found_by": row.found_by_name or "Ecommee"},
            request=request,
        )  # fmt: skip

    @target.get("", response_model=ApiResponse[list[LinkRead]], summary="Client links, newest first")
    async def links(by: Creator = Depends(who), session: AsyncSession = Depends(get_db)):
        data = [await _link(session, row) for row in await service.listing(session, by)]
        await session.commit()
        return ok(data, message="Client links")

    @target.get("/options", response_model=ApiResponse[Options], summary="Template levels, with prices")
    async def options(by: Creator = Depends(who), session: AsyncSession = Depends(get_db)):
        data = await _options(session)
        await session.commit()
        return ok(data, message="Options")

    @target.post("/quote", response_model=ApiResponse[QuoteRead], summary="The total for a choice")
    async def quote(data: QuoteBody, by: Creator = Depends(who), session: AsyncSession = Depends(get_db)):
        choice, custom = data.model_dump(exclude={"custom_request_id"}), None
        if data.custom_request_id:
            custom = await service.get_request(session, by, data.custom_request_id)
            service.require_quote(custom)
            choice.update(plan_code="CUSTOM", level=prices.DEFAULT)
        elif data.plan_code not in prices.PLANS:
            raise ValidationError("Choose Basic or Pro, or start from a quote.")
        q = _quote(await prices.quote(session, **choice, custom=custom))
        await session.commit()
        return ok(q, message="Total")

    @target.post("", response_model=ApiResponse[LinkRead], status_code=201, summary="Create a client and their private link")
    async def create(data: LinkCreate, request: Request, by: Creator = Depends(who), session: AsyncSession = Depends(get_db)):
        if by.kind != ME:
            await rate_limit.enforce("client-link-create", str(by.person_id), limit=60, window_seconds=3600)
        row = await service.create(session, by, **data.model_dump())
        await audit(session, by, row, "created", "client link created", request)
        out = await _link(session, row)
        await session.commit()
        return ok(out, message="Link ready")

    @target.post("/{link_id}/{action}", response_model=ApiResponse[LinkRead], summary="Mark as sent, renew or cancel")
    async def act(link_id: UUID, action: Literal["sent", "renew", "cancel"], request: Request, by: Creator = Depends(who), session: AsyncSession = Depends(get_db)):
        row = await service.get(session, by, link_id)
        await (service.renew(session, row) if action == "renew" else {"sent": service.mark_sent, "cancel": service.cancel}[action](row))
        if action != "sent":
            await audit(session, by, row, action, "client link renewed" if action == "renew" else "client link cancelled", request)
        out = await _link(session, row)
        await session.commit()
        return ok(out, message="Saved")


# --------------------------------------------- Super admin: prices, people


class PriceRead(BaseModel):
    key: str
    name: str
    amount: int


class PriceWrite(BaseModel):
    amount: int = Field(ge=0, le=10_000_000)


def _price(row) -> PriceRead:
    return PriceRead(key=row.key, name=prices.item_name(row.key), amount=row.amount)


class PersonRead(BaseModel):
    kind: Literal["partner", "salesperson"]
    id: UUID
    name: str
    active: bool
    can_create_links: bool


class PersonWrite(BaseModel):
    can_create_links: bool


async def _person(p: Partner | Salesperson) -> PersonRead:
    partner = isinstance(p, Partner)
    return PersonRead(
        kind=PARTNER if partner else SALESPERSON, id=p.id, name=p.name, active=p.status == "active" if partner else p.is_active,
        can_create_links=p.can_create_links,
    )  # fmt: skip


@router.get("/prices", response_model=ApiResponse[list[PriceRead]], summary="One-time prices: template levels and own domain")
async def price_list(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    rows = await prices.items(session)
    await session.commit()
    return ok([_price(rows[key]) for key in prices.FIRST_PRICES], message="Prices")


@router.put("/prices/{key}", response_model=ApiResponse[PriceRead], summary="Change a price")
async def save_price(key: str, data: PriceWrite, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    row, changes = await prices.set_price(session, key, data.amount, admin.email)
    if changes:
        await record_platform_event(session, admin.email, "price.updated", "price", key, f"{prices.item_name(key)}: price edited", changes, request=request)  # fmt: skip
    await session.commit()
    return ok(_price(row), message="Price saved")


@router.get("/people", response_model=ApiResponse[list[PersonRead]], summary="Partners and salespeople, and who may create links")
async def people(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    partners = (await session.scalars(select(Partner).order_by(Partner.name))).all()
    sales = (await session.scalars(select(Salesperson).order_by(Salesperson.name))).all()
    return ok([await _person(p) for p in (*partners, *sales)], message="People")


@router.put("/people/{kind}/{person_id}", response_model=ApiResponse[PersonRead], summary="Let someone create client links, or stop them")
async def set_person(
    kind: Literal["partner", "salesperson"], person_id: UUID, data: PersonWrite, request: Request, admin: PlatformAdmin,
    session: AsyncSession = Depends(get_db),
):  # fmt: skip
    person = await session.get(Partner if kind == PARTNER else Salesperson, person_id)
    if person is None:
        raise NotFoundError("Person not found")
    if person.can_create_links != data.can_create_links:
        person.can_create_links = data.can_create_links
        await record_platform_event(
            session, admin.email, "client_link.permission", kind, str(person.id),
            f"{person.name}: creating client links turned {'on' if data.can_create_links else 'off'}", request=request,
        )  # fmt: skip
    out = await _person(person)
    await session.commit()
    return ok(out, message="Saved")


# ------------------------------------------------------- Custom requests


class RequestCreate(BaseModel):
    model_config = {"extra": "forbid"}

    client_name: str = Field(min_length=1, max_length=150)
    need: str = Field(min_length=3, max_length=4000)
    problem: str | None = Field(default=None, max_length=4000)
    example_url: str | None = Field(default=None, max_length=2048, pattern=r"^https?://\S+$")  # a page, or an uploaded picture
    budget: str | None = Field(default=None, max_length=100)
    deadline: str | None = Field(default=None, max_length=100)


class RequestRead(RequestCreate):
    model_config = {"extra": "ignore", "from_attributes": True}

    id: UUID
    state: str = ""
    asked_by: str
    question: str | None
    answer: str | None
    setup_price: int | None
    upfront_price: int | None
    monthly_price: int | None
    yearly_price: int | None
    days: int | None
    included: str | None
    not_included: str | None
    valid_until: datetime | None
    created_at: datetime


class AnswerBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class RespondBody(BaseModel):
    question: str | None = Field(default=None, min_length=3, max_length=2000)
    decline: str | None = Field(default=None, min_length=3, max_length=2000)


class QuoteWrite(BaseModel):
    """Paise. The part paid upfront is taken with the first month; the rest is due before going live."""

    setup_price: int = Field(gt=0, le=100_000_000)
    upfront_price: int = Field(gt=0, le=100_000_000)
    monthly_price: int | None = Field(default=None, ge=0, le=10_000_000)
    yearly_price: int | None = Field(default=None, ge=0, le=100_000_000)
    days: int = Field(gt=0, le=365)
    included: str = Field(min_length=3, max_length=4000)
    not_included: str = Field(min_length=3, max_length=4000)


def _request(row: CustomRequest) -> RequestRead:
    read = RequestRead.model_validate(row)
    read.state = service.quote_state(row)
    return read


def _request_routes(target: APIRouter, who) -> None:
    @target.get("", response_model=ApiResponse[list[RequestRead]], summary="Custom requests, newest first")
    async def listing(by: Creator = Depends(who), session: AsyncSession = Depends(get_db)):
        return ok([_request(r) for r in await service.requests(session, by)], message="Custom requests")

    @target.post("", response_model=ApiResponse[RequestRead], status_code=201, summary="Ask for a price")
    async def ask(data: RequestCreate, by: Creator = Depends(who), session: AsyncSession = Depends(get_db)):
        if by.kind != ME:
            await rate_limit.enforce("custom-request", str(by.person_id), limit=30, window_seconds=3600)
        row = await service.ask_price(session, by, **data.model_dump())
        await session.commit()
        await session.refresh(row)
        return ok(_request(row), message="Sent to the Ecommee team")

    @target.post("/{request_id}/answer", response_model=ApiResponse[RequestRead], summary="Answer the team's question")
    async def answer(request_id: UUID, data: AnswerBody, by: Creator = Depends(who), session: AsyncSession = Depends(get_db)):
        row = await service.get_request(session, by, request_id)
        await service.answer(session, by, row, data.text)
        await session.commit()
        await session.refresh(row)
        return ok(_request(row), message="Answer sent")

    @target.post("/picture", response_model=ApiResponse[dict], status_code=201, summary="Upload an example picture")
    async def picture(file: UploadFile = File(), by: Creator = Depends(who)):
        owner = by.person_id or UUID(int=0)
        await rate_limit.enforce("custom-request-picture", str(owner), limit=60, window_seconds=3600)
        return ok({"url": await _store(owner, file)}, message="Picture uploaded")


async def _store(owner: UUID, file: UploadFile) -> str:
    from app.catalogue.uploads import store_image

    return await store_image(owner, file.content_type or "", await file.read(get_settings().max_upload_bytes + 1))


async def _team_reply(session: AsyncSession, admin, request: Request, row: CustomRequest, action: str, changes: dict) -> ApiResponse[RequestRead]:
    await record_platform_event(session, admin.email, f"custom_request.{action}", "custom_request", str(row.id), f"{row.client_name}: {action}", changes, request=request)  # fmt: skip
    await session.commit()
    await session.refresh(row)
    return ok(_request(row), message="Saved")


requests_router = APIRouter(prefix="/platform/admin/custom-requests", tags=["Client Links"], dependencies=GATE)


@requests_router.put("/{request_id}/quote", response_model=ApiResponse[RequestRead], summary="Set the price (valid 15 days)")
async def set_quote(request_id: UUID, data: QuoteWrite, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    by = Creator(ME, admin.email)
    row = await service.get_request(session, by, request_id)
    await service.set_quote(row, by, **data.model_dump())
    return await _team_reply(session, admin, request, row, "quoted", data.model_dump())


@requests_router.post("/{request_id}/reply", response_model=ApiResponse[RequestRead], summary="Ask a question, or decline")
async def reply(request_id: UUID, data: RespondBody, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    if bool(data.question) == bool(data.decline):
        raise ValidationError("Write a question, or a reason for declining.")
    row = await service.get_request(session, Creator(ME, admin.email), request_id)
    await service.respond(row, question=data.question, decline=data.decline)
    return await _team_reply(session, admin, request, row, "question asked" if data.question else "declined", {})


PARTNERS_ON = [*GATE, flags.flag_required(flags.PlatformFlag.PARTNERS)]
partner_router = APIRouter(prefix="/partner/client-links", tags=["Client Links"], dependencies=PARTNERS_ON)
sales_router = APIRouter(prefix="/sales/client-links", tags=["Client Links"], dependencies=GATE)
partner_requests = APIRouter(prefix="/partner/custom-requests", tags=["Client Links"], dependencies=PARTNERS_ON)
sales_requests = APIRouter(prefix="/sales/custom-requests", tags=["Client Links"], dependencies=GATE)
for _target, _who in ((router, _admin), (partner_router, _partner), (sales_router, _salesperson)):
    _routes(_target, _who)
for _target, _who in ((requests_router, _admin), (partner_requests, _partner), (sales_requests, _salesperson)):
    _request_routes(_target, _who)
ROUTERS = (router, partner_router, sales_router, requests_router, partner_requests, sales_requests)


# ------------------------------------------------------------- the client


class TokenBody(BaseModel):
    token: str = Field(min_length=20, max_length=100)


class ClientView(BaseModel):
    """What the client sees. An expired or cancelled link shows only the shop's name."""

    state: str
    shop_name: str
    asked: bool
    client_name: str | None = None
    expires_at: datetime | None = None
    quote: QuoteRead | None = None
    email: str | None = None
    whatsapp: str | None = None
    answers: dict[str, Any] = {}
    missing: list[str] = []
    product_limit: int = 0
    levels: list[LevelChoice] = []  # empty for a Custom store: its design is in the quote
    included: list[str] = []
    not_included: str | None = None
    build_days: int | None = None
    policies: dict[str, str] = {}
    refund_terms: list[str] = []
    domain_note: str = ""
    # Once paid: where they sign in (the address is partly hidden).
    sign_in_email: str | None = None


async def _client_view(session: AsyncSession, row: ClientLink) -> ClientView:
    state = service.state(row)
    view = ClientView(state=state, shop_name=row.shop_name, asked=row.renewal_asked_at is not None)
    if state == "paid" and row.email:
        name, _, domain = row.email.partition("@")
        view.sign_in_email = f"{name[:2]}***@{domain}"
    if state != "active":
        return view
    custom = await service.custom_of(session, row)
    view.client_name, view.expires_at, view.quote = row.client_name, row.expires_at, _quote(await service.quote_of(session, row))
    view.email, view.whatsapp, view.answers, view.missing = row.email, row.whatsapp, row.answers or {}, service.missing(row)
    view.product_limit = rules.product_limit("BASIC" if row.plan_code == "BASIC" else "PRO")
    view.levels = [] if custom else (await _options(session)).levels
    if custom:
        view.included, view.not_included, view.build_days = _lines(custom.included), custom.not_included or None, custom.days
    else:
        view.included, view.build_days = await _included(session, row.plan_code), PLAN_SETUP_DAYS.get(row.plan_code)
    view.policies, view.refund_terms, view.domain_note = policies.VERSIONS, list(policies.REFUND), policies.DOMAIN
    return view


def _lines(text: str | None) -> list[str]:
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


async def _included(session: AsyncSession, plan_code: str) -> list[str]:
    """What the plan includes right now, in the same words as Plan & billing."""
    from app.subscriptions.constants import FEATURE_LABELS, PLAN_FREE_REVISIONS
    from app.subscriptions.entitlements import plan_features
    from app.subscriptions.service import plan_by_code

    plan = await plan_by_code(session, plan_code)
    on, changes = plan_features(plan), PLAN_FREE_REVISIONS.get(plan_code, 1)
    return [
        f"Up to {plan.product_limit:,} products, {plan.photo_limit} photos each",
        f"Up to {plan.monthly_order_limit:,} orders a month",
        f"{plan.staff_limit} dashboard login{'s' if plan.staff_limit != 1 else ''}",
        f"{changes} free round{'s' if changes != 1 else ''} of changes before you go live",
        *[label for key, label in FEATURE_LABELS.items() if key in on and key != "powered_by_footer"],
    ]


async def _throttle(request: Request) -> None:
    await rate_limit.enforce("client-link", client_ip(request), limit=240, window_seconds=600)  # autosave and the wait for the payment


# The token travels in the body, never in an API address, so it stays out of the server's request logs.
@public_router.post("/open", response_model=ApiResponse[ClientView], summary="Open a private link")
async def open_link(data: TokenBody, request: Request, session: AsyncSession = Depends(get_db)):
    await _throttle(request)
    row = await service.by_token(session, data.token)
    if service.state(row) == "active" and row.opened_at is None:
        row.opened_at = service._now()
    view = await _client_view(session, row)
    await session.commit()
    return ok(view, message="Your link")


@public_router.post("/ask-new", response_model=ApiResponse[ClientView], summary="Ask for a new link when this one has run out")
async def ask_new(data: TokenBody, request: Request, session: AsyncSession = Depends(get_db)):
    await _throttle(request)
    row = await service.by_token(session, data.token)
    await service.ask_for_new(session, row)
    view = await _client_view(session, row)
    await session.commit()
    return ok(view, message="We've told the team")


class SaveBody(TokenBody):
    """One or more steps. Unknown fields are refused, so no plan or price can be sent."""

    model_config = {"extra": "forbid"}

    answers: dict[str, dict[str, Any]] = Field(default_factory=dict)
    client_name: str | None = Field(default=None, max_length=150)
    email: LowerEmail | None = None
    level: str | None = Field(default=None, max_length=30)
    own_domain: bool | None = None


class PayBody(TokenBody):
    policies: dict[str, str]  # the versions shown on the review page


@public_router.post("/save", response_model=ApiResponse[ClientView], summary="Save the client's details (one or more steps)")
async def save_details(data: SaveBody, request: Request, session: AsyncSession = Depends(get_db)):
    await _throttle(request)
    if len(data.model_dump_json()) > 60_000:
        raise ValidationError("That is too much text. Please shorten it.")
    row = await service.by_token(session, data.token)
    await service.save(session, row, **data.model_dump(exclude={"token"}))
    view = await _client_view(session, row)
    await session.commit()
    return ok(view, message="Saved")


@public_router.post("/picture", response_model=ApiResponse[dict], status_code=201, summary="Upload a logo or product photo")
async def upload_picture(request: Request, token: str = Form(min_length=20, max_length=100), file: UploadFile = File(), session: AsyncSession = Depends(get_db)):
    await _throttle(request)
    row = await service.by_token(session, token)
    service.require_active(row)
    link_id = row.id
    await session.commit()  # don't hold the link while the file is stored
    await rate_limit.enforce("client-link-picture", str(link_id), limit=80, window_seconds=3600)
    return ok({"url": await _store(link_id, file)}, message="Picture uploaded")


@public_router.post("/pay", response_model=ApiResponse[dict], summary="Accept the policies and get the Razorpay order")
async def pay(data: PayBody, request: Request, session: AsyncSession = Depends(get_db)):
    await _throttle(request)
    row = await service.by_token(session, data.token)
    return ok(await service.pay(session, row, data.policies), message="Ready to pay")


@public_router.post("/password", response_model=ApiResponse[dict], summary="Email the choose-your-password link again (after paying)")
async def password_again(data: TokenBody, request: Request, session: AsyncSession = Depends(get_db)):
    from app.notifications.password_reset import request_reset

    await _throttle(request)
    row = await service.by_token(session, data.token)
    if row.paid_at is None or not row.email:
        raise ValidationError("This is for after you have paid.")
    await rate_limit.enforce("client-link-password", str(row.id), limit=3, window_seconds=3600)
    await request_reset(session, row.email)  # to the owner's own address only: never shown here
    return ok({"sent": True}, message="Check your email")
