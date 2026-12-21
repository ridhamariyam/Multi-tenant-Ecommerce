"""Super admin: the Referral Partner Program (/platform/partners/...). Platform admins only; every change is audited.

Money actions (rules, releasing earnings, reversals, payouts, attributions)
record a platform audit event with the admin's email and reason.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import flags
from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.responses import ApiResponse, ok
from app.merchants.dependencies import PlatformAdmin
from app.partners import earnings, service
from app.partners.constants import LEDGER_KINDS, LEDGER_STATUSES, REVERSAL
from app.partners.models import (
    CommissionContract,
    CommissionRule,
    CustomerAttribution,
    LedgerEntry,
    MarketingItem,
    Partner,
    PartnerAlert,
    Payout,
    PayoutAccount,
)
from app.subscriptions.audit import record_platform_event

router = APIRouter(prefix="/platform/partners", tags=["Platform: Partners"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _audit(session, admin, action: str, entity: str, entity_id, summary: str, changes: dict | None = None, request: Request | None = None, tenant_id=None):
    await record_platform_event(session, admin.email, f"partners.{action}", entity, str(entity_id) if entity_id else None, summary,
                                changes, tenant_id=tenant_id, request=request)  # fmt: skip


class Reason(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


# ----------------------------------------------------------------- overview


@router.get("/summary", response_model=ApiResponse[dict], summary="Programme totals")
async def summary(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    count = lambda *w: select(func.count()).select_from(Partner).where(*w)  # noqa: E731
    by_status = dict((await session.execute(select(LedgerEntry.status, func.coalesce(func.sum(LedgerEntry.amount), 0)).group_by(LedgerEntry.status))).all())
    return ok({
        "enabled": flags.enabled(flags.PlatformFlag.PARTNERS),
        "partners": await session.scalar(count()), "pending_partners": await session.scalar(count(Partner.status == "pending")),
        "active_partners": await session.scalar(count(Partner.status == "active")),
        "customers": await session.scalar(select(func.count()).select_from(CustomerAttribution).where(CustomerAttribution.status == "confirmed")),
        "ledger": {k: int(v) for k, v in by_status.items()},
        "open_alerts": await session.scalar(select(func.count()).select_from(PartnerAlert).where(PartnerAlert.status == "open")),
        "open_payouts": await session.scalar(select(func.count()).select_from(Payout).where(Payout.status.in_(("requested", "approved")))),
    }, message="Partner programme")  # fmt: skip


# ------------------------------------------------------------------ partners


def _partner_row(p: Partner, parent: Partner | None, customers: int, earned: int, account: PayoutAccount | None) -> dict:
    return {
        "id": p.id, "name": p.name, "email": p.email, "phone": p.phone, "city": p.city, "status": p.status,
        "referral_code": p.referral_code, "parent": {"id": parent.id, "name": parent.name} if parent else None,
        "invite_slot": p.invite_slot, "created_at": p.created_at, "approved_at": p.approved_at, "status_reason": p.status_reason,
        "customers": customers, "earned": earned,
        "payout_account": {"method": account.method, "masked": account.masked, "holder_name": account.holder_name,
                           "verified": account.verified_at is not None} if account else None,
    }  # fmt: skip


@router.get("", response_model=ApiResponse[list[dict]], summary="Every partner, with customers and earnings")
async def list_partners(admin: PlatformAdmin, session: AsyncSession = Depends(get_db), status: str | None = None, q: str | None = None):
    query = select(Partner).order_by(Partner.created_at.desc())
    if status:
        query = query.where(Partner.status == status)
    if q:
        like = f"%{q.strip().lower()}%"
        query = query.where(func.lower(Partner.name).like(like) | Partner.email.like(like) | Partner.referral_code.like(q.strip().upper() + "%"))
    partners = (await session.scalars(query)).all()
    out = []
    for p in partners:
        parent = await session.get(Partner, p.parent_id) if p.parent_id else None
        customers = await session.scalar(select(func.count()).where(CustomerAttribution.partner_id == p.id, CustomerAttribution.status == "confirmed"))
        earned = await session.scalar(select(func.coalesce(func.sum(LedgerEntry.amount), 0)).where(
            LedgerEntry.partner_id == p.id, LedgerEntry.status.notin_(("rejected", "reversed"))))  # fmt: skip
        account = await session.scalar(select(PayoutAccount).where(PayoutAccount.partner_id == p.id))
        out.append(_partner_row(p, parent, int(customers or 0), int(earned or 0), account))
    return ok(out, message="Partners")


class StatusChange(BaseModel):
    action: Literal["approve", "suspend", "reactivate"]
    reason: str | None = Field(default=None, max_length=500)


@router.post("/{partner_id}/status", response_model=ApiResponse[dict], summary="Approve, suspend or reactivate a partner")
async def change_status(partner_id: UUID, data: StatusChange, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    partner = await session.scalar(select(Partner).where(Partner.id == partner_id).with_for_update())
    if partner is None:
        raise NotFoundError("Partner not found")
    before = partner.status
    if data.action == "approve":
        if partner.status != "pending":
            raise ConflictError("Only a pending partner can be approved.")
        partner.status, partner.approved_at, partner.approved_by = "active", _now(), admin.email
    elif data.action == "suspend":
        if not (data.reason or "").strip():
            raise ValidationError("Give a reason for suspending.")
        partner.status, partner.suspended_at = "suspended", _now()
        partner.token_version += 1  # signs them out everywhere
    else:
        if partner.status != "suspended":
            raise ConflictError("Only a suspended partner can be reactivated.")
        partner.status, partner.suspended_at = "active", None
    partner.status_reason = (data.reason or "").strip() or None
    await _audit(session, admin, data.action, "partner", partner.id, f"Partner {partner.name}: {before} -> {partner.status}",
                 {"reason": partner.status_reason}, request)  # fmt: skip
    await session.commit()
    return ok({"id": partner.id, "status": partner.status}, message="Partner updated")


class PartnerEdit(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=255)
    phone: str | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=80)


@router.put("/{partner_id}", response_model=ApiResponse[dict], summary="Correct a partner's name, email, phone or city")
async def edit_partner(partner_id: UUID, data: PartnerEdit, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    partner = await session.scalar(select(Partner).where(Partner.id == partner_id).with_for_update())
    if partner is None:
        raise NotFoundError("Partner not found")
    email = data.email.strip().lower()
    if "@" not in email or "." not in email.rpartition("@")[2]:
        raise ValidationError("Enter a valid email address.", details=[{"field": "email", "message": "Invalid"}])
    taken = await session.scalar(select(Partner.id).where(Partner.email == email, Partner.id != partner.id))
    if taken is not None:
        raise ConflictError("Another partner already uses this email.")
    before = {"name": partner.name, "email": partner.email, "phone": partner.phone, "city": partner.city}
    if email != partner.email:
        partner.token_version += 1  # a new sign-in address signs the old sessions out
    partner.name, partner.email = data.name.strip(), email
    partner.phone, partner.city = (data.phone or "").strip() or None, (data.city or "").strip() or None
    after = {"name": partner.name, "email": partner.email, "phone": partner.phone, "city": partner.city}
    await _audit(session, admin, "edit", "partner", partner.id, f"Partner {partner.name}: details corrected", {"before": before, "after": after}, request)  # fmt: skip
    await session.commit()
    return ok({"id": partner.id, **after}, message="Partner saved")


class PartnerAdd(PartnerEdit):
    pass


async def _setup_link(session: AsyncSession, partner: Partner) -> str:
    """Email a set-password link (also returned, to send on WhatsApp). A new link replaces the last one."""
    from app.core.config import get_settings
    from app.notifications import email as mail
    from app.partners.security import create_partner_token

    partner.token_version += 1  # an older link (and any session) stops working
    token = create_partner_token(partner.id, partner.token_version, "partner_setup")
    link = f"{get_settings().console_base_url}/partner/setup?token={token}"
    paragraphs = [
        f"Hi {partner.name},",
        "The Ecommee team has made you an Ecommee partner. Introduce businesses to Ecommee and earn from the plans they pay for.",
        f"Your partner code: {partner.referral_code}.",
        "Choose your password and read the partner terms with the button below (the link works once, for 7 days).",
    ]
    await mail.enqueue(
        session, kind="partner-invite", dedupe_key=f"partner-invite:{partner.id}:{partner.token_version}",
        to=partner.email, subject="You're an Ecommee partner", text="\n\n".join(paragraphs + [link]),
        html_body=mail.ecommee_html("Welcome, partner", paragraphs, ("Choose your password", link)),
    )  # fmt: skip
    return link


@router.post("", response_model=ApiResponse[dict], status_code=201, summary="Add a partner (they choose a password and accept the terms from an emailed link)")
async def add_partner(data: PartnerAdd, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    import secrets

    from app.auth.security import hash_password

    email = data.email.strip().lower()
    if "@" not in email or "." not in email.rpartition("@")[2]:
        raise ValidationError("Enter a valid email address.", details=[{"field": "email", "message": "Invalid"}])
    if await session.scalar(select(Partner.id).where(Partner.email == email)) is not None:
        raise ConflictError("A partner with this email already exists.")
    partner = Partner(
        email=email, password_hash=await hash_password(secrets.token_urlsafe(32)), name=data.name.strip(),
        phone=(data.phone or "").strip() or None, city=(data.city or "").strip() or None,
        referral_code=await service._new_code(session), terms_accepted_at=None,
        status="active", approved_at=_now(), approved_by=admin.email,
    )  # fmt: skip
    session.add(partner)
    await session.flush()
    link = await _setup_link(session, partner)
    await _audit(session, admin, "add", "partner", partner.id, f"Partner {partner.name} added by the team",
                 {"name": partner.name, "email": partner.email, "phone": partner.phone, "city": partner.city}, request)  # fmt: skip
    await session.commit()
    return ok({"id": partner.id, "referral_code": partner.referral_code, "setup_link": link}, message="Partner added")


@router.post("/{partner_id}/setup-link", response_model=ApiResponse[dict], summary="Send a partner a new set-password link")
async def resend_setup_link(partner_id: UUID, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    partner = await session.scalar(select(Partner).where(Partner.id == partner_id).with_for_update())
    if partner is None:
        raise NotFoundError("Partner not found")
    if partner.status == "suspended":
        raise ConflictError("Reactivate the partner first.")
    link = await _setup_link(session, partner)
    await _audit(session, admin, "setup_link", "partner", partner.id, f"Set-password link sent to {partner.name}", {"email": partner.email}, request)  # fmt: skip
    await session.commit()
    return ok({"id": partner.id, "setup_link": link}, message="Link sent")


@router.delete("/{partner_id}", response_model=ApiResponse[None], summary="Remove a partner with no customers, earnings or invited partners")
async def delete_partner(partner_id: UUID, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    """A partner with any history (customers, earnings, payouts, invited partners, alerts) is kept for the records: suspend them instead."""
    from sqlalchemy import delete

    partner = await session.scalar(select(Partner).where(Partner.id == partner_id).with_for_update())
    if partner is None:
        raise NotFoundError("Partner not found")
    history = [
        select(func.count()).select_from(Partner).where(Partner.parent_id == partner.id),
        select(func.count()).select_from(CustomerAttribution).where(CustomerAttribution.partner_id == partner.id),
        select(func.count()).select_from(LedgerEntry).where(LedgerEntry.partner_id == partner.id),
        select(func.count()).select_from(Payout).where(Payout.partner_id == partner.id),
        select(func.count()).select_from(PartnerAlert).where(PartnerAlert.partner_id == partner.id),
        select(func.count()).select_from(CommissionContract).where(
            (CommissionContract.partner_id == partner.id) | (CommissionContract.level1_partner_id == partner.id) | (CommissionContract.level2_partner_id == partner.id)
        ),
    ]
    for query in history:
        if await session.scalar(query):
            raise ConflictError("This partner has customers, earnings or invited partners, so they are kept for the records. Suspend them instead.")
    await session.execute(delete(PayoutAccount).where(PayoutAccount.partner_id == partner.id))
    await _audit(session, admin, "delete", "partner", partner.id, f"Partner {partner.name} removed",
                 {"name": partner.name, "email": partner.email, "referral_code": partner.referral_code}, request)  # fmt: skip
    await session.delete(partner)
    await session.commit()
    return ok(None, message="Partner removed")


@router.get("/tree", response_model=ApiResponse[list[dict]], summary="The whole referral network as a tree")
async def tree(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    partners = (await session.scalars(select(Partner).order_by(Partner.created_at))).all()
    counts = dict((await session.execute(
        select(CustomerAttribution.partner_id, func.count()).where(CustomerAttribution.status == "confirmed").group_by(CustomerAttribution.partner_id)
    )).all())  # fmt: skip
    nodes = {p.id: {"id": p.id, "name": p.name, "code": p.referral_code, "status": p.status, "customers": int(counts.get(p.id, 0)), "children": []} for p in partners}
    roots = []
    for p in partners:
        (nodes[p.parent_id]["children"] if p.parent_id in nodes else roots).append(nodes[p.id])
    return ok(roots, message="Network")


@router.post("/{partner_id}/payout-account/verify", response_model=ApiResponse[dict], summary="Mark a partner's payout details as checked")
async def verify_payout_account(partner_id: UUID, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    account = await session.scalar(select(PayoutAccount).where(PayoutAccount.partner_id == partner_id).with_for_update())
    if account is None:
        raise NotFoundError("This partner has no payout details")
    account.verified_at, account.verified_by = _now(), admin.email
    await _audit(session, admin, "payout_account.verify", "partner", partner_id, f"Payout details verified ({account.masked})", None, request)
    await session.commit()
    return ok({"verified": True}, message="Verified")


# --------------------------------------------------------------- attributions


@router.get("/attributions", response_model=ApiResponse[list[dict]], summary="Which customer came from which partner")
async def attributions(admin: PlatformAdmin, session: AsyncSession = Depends(get_db), partner_id: UUID | None = None):
    from app.tenants.models import Tenant

    query = (
        select(CustomerAttribution, Tenant.name, Partner.name, CommissionContract)
        .join(Tenant, Tenant.id == CustomerAttribution.tenant_id)
        .join(Partner, Partner.id == CustomerAttribution.partner_id)
        .outerjoin(CommissionContract, CommissionContract.tenant_id == CustomerAttribution.tenant_id)
        .order_by(CustomerAttribution.created_at.desc())
    )
    if partner_id:
        query = query.where(CustomerAttribution.partner_id == partner_id)
    rows = (await session.execute(query)).all()
    return ok([{
        "id": a.id, "tenant_id": a.tenant_id, "business": business, "partner_id": a.partner_id, "partner": partner, "code": a.code_used,
        "status": a.status, "source": a.source, "assigned_by": a.assigned_by, "created_at": a.created_at, "confirmed_at": a.confirmed_at,
        "contract": {"plan_code": c.plan_code, "monthly_commission": c.monthly_commission, "commission_months": c.commission_months,
                     "level1_reward": c.level1_reward, "level2_reward": c.level2_reward, "started_at": c.started_at,
                     "ended_at": c.ended_at, "end_reason": c.end_reason} if c else None,
    } for a, business, partner, c in rows], message="Attributions")  # fmt: skip


class Assign(BaseModel):
    tenant_id: UUID
    code: str = Field(min_length=3, max_length=16)
    reason: str = Field(min_length=5, max_length=500)


@router.post("/attributions", response_model=ApiResponse[dict], status_code=201, summary="Attribute an existing customer to a partner (audited)")
async def assign(data: Assign, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    row = await service.assign_customer(session, tenant_id=data.tenant_id, code=data.code, reason=data.reason, actor=admin.email)
    await _audit(session, admin, "attribution.assign", "brand", data.tenant_id, f"Customer attributed to partner {row.code_used}",
                 {"reason": data.reason}, request, tenant_id=data.tenant_id)  # fmt: skip
    await session.commit()
    return ok({"id": row.id, "status": row.status}, message="Attributed. Earnings start from the customer's next verified payment.")


@router.post("/attributions/{attribution_id}/void", response_model=ApiResponse[dict], summary="Void a pending attribution (audited)")
async def void_attribution(attribution_id: UUID, data: Reason, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    row = await session.scalar(select(CustomerAttribution).where(CustomerAttribution.id == attribution_id).with_for_update())
    if row is None:
        raise NotFoundError("Attribution not found")
    if row.status != "pending":
        raise ConflictError("Only a pending attribution can be voided. Reverse a confirmed customer's earnings instead.")
    row.status, row.note = "void", data.reason
    await _audit(session, admin, "attribution.void", "brand", row.tenant_id, "Partner attribution voided", {"reason": data.reason}, request, tenant_id=row.tenant_id)
    await session.commit()
    return ok({"id": row.id, "status": row.status}, message="Voided")


# --------------------------------------------------------------------- rules


class RuleWrite(BaseModel):
    plan_code: Literal["BASIC", "PRO", "CUSTOM"]
    effective_from: datetime
    enabled: bool = True
    monthly_commission: int | None = Field(default=None, ge=0, le=10_000_000)
    commission_months: int = Field(default=12, ge=0, le=120)
    level1_reward: int | None = Field(default=None, ge=0, le=10_000_000)
    level2_reward: int | None = Field(default=None, ge=0, le=10_000_000)
    hold_days: int = Field(default=7, ge=0, le=365)
    note: str | None = Field(default=None, max_length=500)


def _rule(r: CommissionRule) -> dict:
    return {c.key: getattr(r, c.key) for c in CommissionRule.__table__.columns}


@router.get("/rules", response_model=ApiResponse[list[dict]], summary="Commission rules, every version")
async def rules(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    await service.seed_rules(session)
    await session.commit()
    rows = (await session.scalars(select(CommissionRule).order_by(CommissionRule.plan_code, CommissionRule.version.desc()))).all()
    return ok([_rule(r) for r in rows], message="Rules")


@router.post("/rules", response_model=ApiResponse[dict], status_code=201, summary="Add a new version of a plan's rule")
async def add_rule(data: RuleWrite, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    """Versions are never edited: customers already acquired keep their contract's terms."""
    if data.effective_from.tzinfo is None:
        raise ValidationError("Give the start time with a time zone.")
    latest = await session.scalar(select(func.max(CommissionRule.version)).where(CommissionRule.plan_code == data.plan_code))
    rule = CommissionRule(version=int(latest or 0) + 1, created_by=admin.email, **data.model_dump())
    session.add(rule)
    await session.flush()
    await _audit(session, admin, "rule.add", "commission_rule", rule.id, f"{data.plan_code} commission rule v{rule.version}", data.model_dump(mode="json"), request)
    await session.commit()
    return ok(_rule(rule), message="Rule saved. It applies to customers whose first payment comes after its start.")


# -------------------------------------------------------------------- ledger


def _entry(e: LedgerEntry, partner: str | None, business: str | None) -> dict:
    return {
        "id": e.id, "partner_id": e.partner_id, "partner": partner, "tenant_id": e.tenant_id, "customer": business, "kind": e.kind,
        "amount": e.amount, "status": e.status, "period_number": e.period_number, "plan_payment_id": e.plan_payment_id,
        "reverses_id": e.reverses_id, "hold_until": e.hold_until, "created_at": e.created_at, "status_changed_at": e.status_changed_at,
        "status_changed_by": e.status_changed_by, "note": e.note,
    }  # fmt: skip


async def _ledger_rows(session, partner_id, status, kind, tenant_id, date_from, date_to, period_number) -> list[dict]:
    from app.tenants.models import Tenant

    query = (
        select(LedgerEntry, Partner.name, Tenant.name)
        .join(Partner, Partner.id == LedgerEntry.partner_id)
        .outerjoin(Tenant, Tenant.id == LedgerEntry.tenant_id)
        .order_by(LedgerEntry.created_at.desc())
        .limit(5000)
    )
    if partner_id:
        query = query.where(LedgerEntry.partner_id == partner_id)
    if status:
        query = query.where(LedgerEntry.status == status)
    if kind:
        query = query.where(LedgerEntry.kind == kind)
    if tenant_id:
        query = query.where(LedgerEntry.tenant_id == tenant_id)
    if date_from:
        query = query.where(LedgerEntry.created_at >= date_from)
    if date_to:
        query = query.where(LedgerEntry.created_at < date_to)
    if period_number:
        query = query.where(LedgerEntry.period_number == period_number)
    return [_entry(e, p, b) for e, p, b in (await session.execute(query)).all()]


@router.get("/ledger", response_model=ApiResponse[list[dict]], summary="Earnings and reversals, filtered")
async def ledger(
    admin: PlatformAdmin, session: AsyncSession = Depends(get_db), partner_id: UUID | None = None,
    status: Literal[LEDGER_STATUSES] | None = None, kind: Literal[LEDGER_KINDS] | None = None,  # type: ignore[valid-type]
    tenant_id: UUID | None = None, date_from: datetime | None = None, date_to: datetime | None = None,
    period_number: int | None = Query(default=None, ge=1, le=120),
):
    return ok(await _ledger_rows(session, partner_id, status, kind, tenant_id, date_from, date_to, period_number), message="Ledger")


@router.get("/ledger.csv", summary="The ledger as CSV (same filters)")
async def ledger_csv(
    admin: PlatformAdmin, session: AsyncSession = Depends(get_db), partner_id: UUID | None = None,
    status: Literal[LEDGER_STATUSES] | None = None, kind: Literal[LEDGER_KINDS] | None = None,  # type: ignore[valid-type]
    tenant_id: UUID | None = None, date_from: datetime | None = None, date_to: datetime | None = None,
    period_number: int | None = Query(default=None, ge=1, le=120),
):
    rows = await _ledger_rows(session, partner_id, status, kind, tenant_id, date_from, date_to, period_number)
    columns = ["created_at", "partner", "customer", "kind", "period_number", "amount_rupees", "status", "hold_until", "status_changed_by", "note", "id"]
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(columns)
    for r in rows:
        writer.writerow([r["created_at"], r["partner"], r["customer"], r["kind"], r["period_number"], f"{r['amount'] / 100:.2f}",
                         r["status"], r["hold_until"], r["status_changed_by"], _csv_safe(r["note"]), r["id"]])  # fmt: skip
    return StreamingResponse(iter([out.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="partner-ledger.csv"'})  # fmt: skip


def _csv_safe(value):
    """Spreadsheet formula injection: a leading = + - @ is made plain text."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value


class Release(BaseModel):
    entry_ids: list[UUID] = Field(min_length=1, max_length=1000)


@router.post("/ledger/release", response_model=ApiResponse[dict], summary="Make approved earnings available for payout")
async def release(data: Release, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    rows = (await session.scalars(select(LedgerEntry).where(LedgerEntry.id.in_(data.entry_ids)).with_for_update())).all()
    moved = 0
    for row in rows:
        if row.status == "approved" and row.kind != REVERSAL:
            row.status, row.status_changed_at, row.status_changed_by = "available", _now(), admin.email
            moved += 1
    await _audit(session, admin, "ledger.release", "partner_ledger", None, f"{moved} earnings made available", {"ids": [str(i) for i in data.entry_ids]}, request)
    await session.commit()
    return ok({"released": moved}, message=f"{moved} made available")


@router.post("/ledger/{entry_id}/reject", response_model=ApiResponse[dict], summary="Refuse an earning that is not paid yet")
async def reject(entry_id: UUID, data: Reason, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    row = await session.scalar(select(LedgerEntry).where(LedgerEntry.id == entry_id).with_for_update())
    if row is None:
        raise NotFoundError("Ledger entry not found")
    if row.status not in ("pending", "approved", "available") or row.kind == REVERSAL:
        raise ConflictError("Only an unpaid earning can be rejected. Reverse a paid one instead.")
    row.status, row.status_changed_at, row.status_changed_by, row.note = "rejected", _now(), admin.email, data.reason
    await _audit(session, admin, "ledger.reject", "partner_ledger", row.id, f"Earning rejected ({row.amount / 100:.2f})", {"reason": data.reason}, request)
    await session.commit()
    return ok({"id": row.id, "status": row.status}, message="Rejected")


@router.post("/ledger/{entry_id}/reverse", response_model=ApiResponse[dict], summary="Reverse an earning (refund, chargeback, correction)")
async def reverse(entry_id: UUID, data: Reason, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    row = await session.scalar(select(LedgerEntry).where(LedgerEntry.id == entry_id).with_for_update())
    if row is None:
        raise NotFoundError("Ledger entry not found")
    reversal = await earnings.reverse(session, row, reason=data.reason, actor=admin.email)
    if reversal is None:
        raise ConflictError("This earning is already reversed or rejected.")
    await _audit(session, admin, "ledger.reverse", "partner_ledger", row.id, f"Earning reversed ({row.amount / 100:.2f})", {"reason": data.reason}, request)
    await session.commit()
    return ok({"id": row.id, "status": row.status}, message="Reversed")


@router.post("/ledger/settle", response_model=ApiResponse[dict], summary="Approve earnings whose hold is over (the scheduler does this hourly)")
async def settle_now(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    return ok({"approved": await earnings.settle(session)}, message="Settled")


# ------------------------------------------------------------------- payouts


@router.get("/payouts", response_model=ApiResponse[list[dict]], summary="Payout requests and records")
async def payouts(admin: PlatformAdmin, session: AsyncSession = Depends(get_db), status: str | None = None):
    query = select(Payout, Partner.name).join(Partner, Partner.id == Payout.partner_id).order_by(Payout.requested_at.desc())
    if status:
        query = query.where(Payout.status == status)
    return ok([{
        "id": p.id, "partner_id": p.partner_id, "partner": name, "amount": p.amount, "status": p.status, "account_masked": p.account_masked,
        "requested_at": p.requested_at, "decided_at": p.decided_at, "decided_by": p.decided_by, "paid_at": p.paid_at,
        "reference": p.reference, "note": p.note,
    } for p, name in (await session.execute(query)).all()], message="Payouts")  # fmt: skip


class PayoutDecision(BaseModel):
    action: Literal["approve", "paid", "failed", "reject"]
    reference: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=500)


@router.post("/payouts/{payout_id}", response_model=ApiResponse[dict], summary="Approve, mark paid (manual transfer), failed or reject")
async def decide(payout_id: UUID, data: PayoutDecision, request: Request, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    payout = await service.decide_payout(session, payout_id, action=data.action, actor=admin.email, reference=data.reference, note=data.note)
    await _audit(session, admin, f"payout.{data.action}", "partner_payout", payout.id, f"Payout {payout.amount / 100:.2f} -> {payout.status}",
                 {"reference": data.reference, "note": data.note}, request)  # fmt: skip
    await session.commit()
    return ok({"id": payout.id, "status": payout.status}, message="Payout updated")


# -------------------------------------------------------------------- alerts


@router.get("/alerts", response_model=ApiResponse[list[dict]], summary="Fraud and policy alerts")
async def alerts(admin: PlatformAdmin, session: AsyncSession = Depends(get_db), status: Literal["open", "resolved"] = "open"):
    rows = (await session.scalars(select(PartnerAlert).where(PartnerAlert.status == status).order_by(PartnerAlert.created_at.desc()).limit(500))).all()
    return ok([{"id": a.id, "kind": a.kind, "message": a.message, "partner_id": a.partner_id, "tenant_id": a.tenant_id,
                "created_at": a.created_at, "resolved_by": a.resolved_by} for a in rows], message="Alerts")  # fmt: skip


@router.post("/alerts/{alert_id}/resolve", response_model=ApiResponse[dict], summary="Mark an alert handled")
async def resolve_alert(alert_id: UUID, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    alert = await session.get(PartnerAlert, alert_id)
    if alert is None:
        raise NotFoundError("Alert not found")
    alert.status, alert.resolved_by, alert.resolved_at = "resolved", admin.email, _now()
    await session.commit()
    return ok({"id": alert.id}, message="Resolved")


# --------------------------------------------------------------- marketing kit


class MarketingWrite(BaseModel):
    kind: Literal["brochure", "poster", "pricing", "demo", "script", "feature", "faq", "whatsapp"]
    title: str = Field(min_length=2, max_length=160)
    body: str | None = Field(default=None, max_length=20000)
    url: str | None = Field(default=None, max_length=500, pattern=r"^https://")
    sort_order: int = 0
    is_published: bool = True


@router.get("/marketing", response_model=ApiResponse[list[dict]], summary="Marketing Kit items")
async def marketing(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    rows = (await session.scalars(select(MarketingItem).order_by(MarketingItem.kind, MarketingItem.sort_order))).all()
    return ok([{c.key: getattr(m, c.key) for c in MarketingItem.__table__.columns} for m in rows], message="Marketing kit")


@router.post("/marketing", response_model=ApiResponse[dict], status_code=201, summary="Add a Marketing Kit item")
async def add_marketing(data: MarketingWrite, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    item = MarketingItem(**data.model_dump())
    session.add(item)
    await session.commit()
    return ok({"id": item.id}, message="Added")


@router.put("/marketing/{item_id}", response_model=ApiResponse[dict], summary="Edit a Marketing Kit item")
async def edit_marketing(item_id: UUID, data: MarketingWrite, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    item = await session.get(MarketingItem, item_id)
    if item is None:
        raise NotFoundError("Item not found")
    for k, v in data.model_dump().items():
        setattr(item, k, v)
    await session.commit()
    return ok({"id": item.id}, message="Saved")


@router.delete("/marketing/{item_id}", response_model=ApiResponse[None], summary="Remove a Marketing Kit item")
async def delete_marketing(item_id: UUID, admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    item = await session.get(MarketingItem, item_id)
    if item is not None:
        await session.delete(item)
        await session.commit()
    return ok(None, message="Removed")


# ------------------------------------------------------------------- reports


@router.get("/reports/performance", response_model=ApiResponse[list[dict]], summary="Per partner: customers, earnings, cost per customer")
async def performance(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    partners = (await session.scalars(select(Partner).order_by(Partner.name))).all()
    out = []
    for p in partners:
        customers = int(await session.scalar(select(func.count()).where(CustomerAttribution.partner_id == p.id, CustomerAttribution.status == "confirmed")) or 0)
        earned = int(await session.scalar(select(func.coalesce(func.sum(LedgerEntry.amount), 0)).where(
            LedgerEntry.partner_id == p.id, LedgerEntry.status.notin_(("rejected", "reversed")))) or 0)  # fmt: skip
        out.append({"partner_id": p.id, "partner": p.name, "status": p.status, "customers": customers, "earned": earned})
    return ok(out, message="Performance")


@router.get("/reports/acquisition-cost", response_model=ApiResponse[list[dict]], summary="Partner earnings per acquired customer, by plan")
async def acquisition_cost(admin: PlatformAdmin, session: AsyncSession = Depends(get_db)):
    rows = (await session.execute(
        select(CommissionContract.plan_code, func.count(func.distinct(CommissionContract.id)), func.coalesce(func.sum(LedgerEntry.amount), 0))
        .outerjoin(LedgerEntry, (LedgerEntry.contract_id == CommissionContract.id) & LedgerEntry.status.notin_(("rejected", "reversed")))
        .group_by(CommissionContract.plan_code)
    )).all()  # fmt: skip
    return ok([{"plan_code": plan, "customers": int(n), "partner_earnings": int(total), "per_customer": int(total) // int(n) if n else 0}
               for plan, n, total in rows], message="Acquisition cost")  # fmt: skip
