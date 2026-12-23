"""Partners: sign-up (free, optionally through an invitation), sign-in, customer attribution, payouts.

Signing up or inviting partners never earns anything; only customers' verified
payments do (app.partners.earnings).
"""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import hash_password, spend_dummy_verification, verify_password
from app.core.error_codes import AuthErrorCode
from app.core.exceptions import AuthenticationError, ConflictError, NotFoundError, ValidationError
from app.core.secret_box import encrypt
from app.partners import earnings
from app.partners.constants import CODE_ALPHABET, CODE_LENGTH, CODE_PREFIX, MAX_DIRECT_PARTNERS, SEED_RULES
from app.partners.models import (
    CommissionRule,
    CustomerAttribution,
    LedgerEntry,
    Partner,
    Payout,
    PayoutAccount,
    PayoutItem,
)
from app.partners.security import create_partner_token


def _now() -> datetime:
    return datetime.now(timezone.utc)


def normalise_code(code: str | None) -> str:
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())[:16]


async def _new_code(session: AsyncSession) -> str:
    for _ in range(20):
        code = CODE_PREFIX + "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        if await session.scalar(select(Partner.id).where(Partner.referral_code == code)) is None:
            return code
    raise RuntimeError("Could not make a unique partner code")


async def active_partner_by_code(session: AsyncSession, code: str | None, *, lock: bool = False) -> Partner | None:
    code = normalise_code(code)
    if not code:
        return None
    query = select(Partner).where(Partner.referral_code == code, Partner.status == "active")
    return await session.scalar(query.with_for_update() if lock else query)


def tokens(partner: Partner) -> dict:
    return {
        "access_token": create_partner_token(partner.id, partner.token_version, "partner_access"),
        "refresh_token": create_partner_token(partner.id, partner.token_version, "partner_refresh"),
        "token_type": "bearer",
    }


async def register(
    session: AsyncSession, *, email: str, password: str, name: str, phone: str | None, city: str | None,
    invite_code: str | None, accept_terms: bool,
) -> Partner:
    """Free sign-up. With an invite code the partner joins under its owner, in one of three slots."""
    if not accept_terms:
        raise ValidationError("Please accept the partner terms.", details=[{"field": "accept_terms", "message": "Required"}])
    email = email.strip().lower()
    if await session.scalar(select(Partner.id).where(Partner.email == email)) is not None:
        raise ConflictError("A partner with this email already exists. Log in instead.")
    parent: Partner | None = None
    slot: int | None = None
    if invite_code:
        # Lock the inviter, so two sign-ups at once cannot take the same last slot
        # (the unique (parent_id, invite_slot) key would refuse the second anyway).
        parent = await active_partner_by_code(session, invite_code, lock=True)
        if parent is None:
            raise ValidationError("That invitation link is not valid.", details=[{"field": "invite_code", "message": "Unknown code"}])
        if parent.email == email:
            raise ValidationError("You cannot invite yourself.")
        taken = set((await session.scalars(select(Partner.invite_slot).where(Partner.parent_id == parent.id))).all())
        free = [n for n in range(1, MAX_DIRECT_PARTNERS + 1) if n not in taken]
        if not free:
            raise ConflictError(f"{parent.name} has already invited {MAX_DIRECT_PARTNERS} partners. Ask for another link, or sign up without one.")
        slot = free[0]
    partner = Partner(
        email=email, password_hash=await hash_password(password), name=name.strip(), phone=(phone or "").strip() or None,
        city=(city or "").strip() or None, referral_code=await _new_code(session), parent_id=parent.id if parent else None,
        invite_slot=slot, terms_accepted_at=_now(), status="pending",
    )  # fmt: skip
    session.add(partner)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError("That invitation was just used up, or the email is taken. Please try again.") from exc
    await session.commit()
    await session.refresh(partner)
    return partner


async def login(session: AsyncSession, email: str, password: str) -> Partner:
    partner = await session.scalar(select(Partner).where(Partner.email == email.strip().lower()))
    if partner is None:
        await spend_dummy_verification()
        raise AuthenticationError("Wrong email or password.", error_code=AuthErrorCode.INVALID_CREDENTIALS)
    if not await verify_password(password, partner.password_hash):
        raise AuthenticationError("Wrong email or password.", error_code=AuthErrorCode.INVALID_CREDENTIALS)
    if partner.status == "suspended":
        raise AuthenticationError("This partner account is suspended. Message us on WhatsApp.", error_code=AuthErrorCode.INVALID_CREDENTIALS)
    if partner.terms_accepted_at is None:
        raise AuthenticationError(
            "Finish setting up first: open the link we emailed you to choose your password.", error_code=AuthErrorCode.INVALID_CREDENTIALS
        )
    partner.last_login_at = _now()
    await session.commit()
    return partner


async def finish_setup(session: AsyncSession, token: str, password: str, accept_terms: bool) -> Partner:
    """A team-added partner's set-password link: choose a password and accept the terms. Works once (it bumps token_version)."""
    from app.partners.security import decode_partner_token

    if not accept_terms:
        raise ValidationError("Please accept the partner terms.", details=[{"field": "accept_terms", "message": "Required"}])
    partner_id, version = decode_partner_token(token, expected_type="partner_setup")
    partner = await session.scalar(select(Partner).where(Partner.id == partner_id).with_for_update())
    if partner is None or partner.token_version != version or partner.status == "suspended":
        raise AuthenticationError("This link has been used or is no longer valid. Ask us for a new one.", error_code=AuthErrorCode.INVALID_TOKEN)
    partner.password_hash = await hash_password(password)
    partner.terms_accepted_at = partner.terms_accepted_at or _now()
    partner.token_version += 1
    partner.last_login_at = _now()
    await session.commit()
    await session.refresh(partner)
    return partner


async def change_password(session: AsyncSession, partner: Partner, current: str, new: str) -> Partner:
    if not await verify_password(current, partner.password_hash):
        raise ValidationError("Your current password is wrong.", details=[{"field": "current_password", "message": "Wrong password"}])
    partner.password_hash = await hash_password(new)
    partner.token_version += 1  # signs out every other session
    await session.commit()
    return partner


# ------------------------------------------------------------- attribution


async def capture_signup(session: AsyncSession, *, code: str | None, tenant_id: uuid.UUID, owner_email: str | None, owner_phone: str | None) -> bool:
    """A brand registered with a partner's customer link: record it, pending until its first verified payment.

    Unknown or inactive codes and self-referrals are ignored (a self-referral raises an alert).
    """
    if not earnings.program_on() or not code:
        return False
    partner = await active_partner_by_code(session, code)
    if partner is None:
        return False
    email = (owner_email or "").strip().lower()
    phone = "".join(ch for ch in (owner_phone or "") if ch.isdigit())[-10:]
    partner_phone = "".join(ch for ch in (partner.phone or "") if ch.isdigit())[-10:]
    if (email and email == partner.email) or (phone and partner_phone and phone == partner_phone):
        await earnings.alert(session, "self_referral", f"{partner.name} used their own partner link to sign up a store. Not attributed.",
                             key=f"self_referral:{tenant_id}", partner_id=partner.id, tenant_id=tenant_id)  # fmt: skip
        return False
    if await session.scalar(select(CustomerAttribution.id).where(CustomerAttribution.tenant_id == tenant_id)) is not None:
        return False
    session.add(CustomerAttribution(tenant_id=tenant_id, partner_id=partner.id, code_used=partner.referral_code))
    await session.flush()
    return True


async def assign_customer(session: AsyncSession, *, tenant_id: uuid.UUID, code: str, reason: str, actor: str) -> CustomerAttribution:
    """The team attributes an existing customer to a partner (audited by the caller). Never re-assigns one."""
    from app.client_links.service import refuse_second_finder

    if await session.scalar(select(CustomerAttribution.id).where(CustomerAttribution.tenant_id == tenant_id)) is not None:
        raise ConflictError("This customer is already attributed to a partner. Attributions are never moved.")
    await refuse_second_finder(session, tenant_id, adding="partner")
    partner = await active_partner_by_code(session, code)
    if partner is None:
        raise ValidationError("No active partner has that code.")
    row = CustomerAttribution(tenant_id=tenant_id, partner_id=partner.id, code_used=partner.referral_code,
                              source="admin", assigned_by=actor, note=reason[:500])  # fmt: skip
    session.add(row)
    await session.flush()
    return row


async def seed_rules(session: AsyncSession, actor: str = "system") -> None:
    """The first version of each plan's rule (Basic decided; Pro and Custom left without amounts)."""
    if await session.scalar(select(func.count()).select_from(CommissionRule)):
        return
    start = datetime(2026, 12, 19, tzinfo=timezone.utc)
    for rule in SEED_RULES:
        session.add(CommissionRule(version=1, effective_from=start, created_by=actor, **rule))
    await session.flush()


# ------------------------------------------------------------------ payouts


def _mask(method: str, value: str) -> str:
    if method == "upi":
        name, _, bank = value.partition("@")
        return f"{name[:2]}***@{bank}" if bank else f"{value[:2]}***"
    return f"A/c ****{value[-4:]}"


async def save_payout_account(session: AsyncSession, partner: Partner, *, method: str, holder_name: str, upi_id: str | None,
                              account_number: str | None, ifsc: str | None) -> PayoutAccount:
    """Save where the partner is paid. Changing it needs the team to verify it again."""
    if method == "upi":
        if not upi_id or "@" not in upi_id:
            raise ValidationError("Enter a UPI ID like name@bank.", details=[{"field": "upi_id", "message": "Invalid UPI ID"}])
        secret, shown = upi_id.strip(), _mask("upi", upi_id.strip())
    else:
        digits = "".join(ch for ch in (account_number or "") if ch.isdigit())
        code = (ifsc or "").strip().upper()
        if not 6 <= len(digits) <= 18 or len(code) != 11:
            raise ValidationError("Enter the account number and the 11-character IFSC.")
        secret, shown = f"{digits}|{code}", f"{_mask('bank', digits)} · {code[:4]}"
    account = await session.scalar(select(PayoutAccount).where(PayoutAccount.partner_id == partner.id).with_for_update())
    if account is None:
        account = PayoutAccount(partner_id=partner.id)
        session.add(account)
    account.method, account.holder_name, account.details_encrypted, account.masked = method, holder_name.strip()[:120], encrypt(secret), shown
    account.verified_at = account.verified_by = None
    await session.commit()
    await session.refresh(account)
    return account


async def balances(session: AsyncSession, partner_id: uuid.UUID) -> dict[str, int]:
    """Sums by status (reversal rows included, so a paid-then-reversed amount comes off 'available')."""
    rows = (
        await session.execute(
            select(LedgerEntry.status, func.coalesce(func.sum(LedgerEntry.amount), 0))
            .where(LedgerEntry.partner_id == partner_id)
            .group_by(LedgerEntry.status)
        )
    ).all()
    return {status: int(total) for status, total in rows}


async def request_payout(session: AsyncSession, partner: Partner) -> Payout:
    """Ask to be paid everything available. One open request at a time; money moves by hand."""
    locked = await session.scalar(select(Partner).where(Partner.id == partner.id).with_for_update())
    if locked is None or locked.status != "active":
        raise ConflictError("Only active partners can ask for a payout.")
    open_payout = await session.scalar(select(Payout.id).where(Payout.partner_id == partner.id, Payout.status.in_(("requested", "approved"))))
    if open_payout is not None:
        raise ConflictError("You already have a payout request in progress.")
    account = await session.scalar(select(PayoutAccount).where(PayoutAccount.partner_id == partner.id))
    if account is None or account.verified_at is None:
        raise ConflictError("Add your payout details and wait for the team to verify them first.")
    rows = (
        await session.scalars(
            select(LedgerEntry).where(LedgerEntry.partner_id == partner.id, LedgerEntry.status == "available").with_for_update()
        )
    ).all()
    total = sum(r.amount for r in rows)
    if total <= 0:
        raise ConflictError("Nothing is available to pay out yet.")
    payout = Payout(partner_id=partner.id, amount=total, account_masked=account.masked, requested_at=_now())
    session.add(payout)
    await session.flush()
    for row in rows:
        session.add(PayoutItem(payout_id=payout.id, ledger_entry_id=row.id, amount=row.amount))
        row.status, row.status_changed_at, row.status_changed_by = "processing", _now(), partner.email
    await session.commit()
    await session.refresh(payout)
    return payout


async def _payout_rows(session: AsyncSession, payout: Payout) -> list[LedgerEntry]:
    ids = select(PayoutItem.ledger_entry_id).where(PayoutItem.payout_id == payout.id)
    return list((await session.scalars(select(LedgerEntry).where(LedgerEntry.id.in_(ids)).with_for_update())).all())


async def decide_payout(session: AsyncSession, payout_id: uuid.UUID, *, action: str, actor: str, reference: str | None, note: str | None) -> Payout:
    """approve | paid (with the bank/UPI reference) | failed | reject. Failed or rejected money is available again."""
    payout = await session.scalar(select(Payout).where(Payout.id == payout_id).with_for_update())
    if payout is None:
        raise NotFoundError("Payout not found")
    allowed = {"approve": ("requested",), "paid": ("approved",), "failed": ("approved",), "reject": ("requested", "approved")}
    if action not in allowed:
        raise ValidationError("Unknown action.")
    if payout.status not in allowed[action]:
        raise ConflictError(f"A {payout.status} payout cannot be marked {action}.")
    now = _now()
    rows = await _payout_rows(session, payout)
    if action == "approve":
        payout.status = "approved"
    elif action == "paid":
        if not (reference or "").strip():
            raise ValidationError("Enter the transfer reference (UTR or UPI reference).")
        payout.status, payout.paid_at, payout.reference = "paid", now, reference.strip()[:100]
        for row in rows:
            row.status, row.status_changed_at, row.status_changed_by = "paid", now, actor
    else:
        payout.status = "failed" if action == "failed" else "rejected"
        # Release the rows so they can be asked for again (a row can sit in one payout only); the
        # payout keeps its amount, status and note as the record of this attempt.
        await session.execute(PayoutItem.__table__.delete().where(PayoutItem.payout_id == payout.id))
        for row in rows:
            row.status, row.status_changed_at, row.status_changed_by = "available", now, actor
    payout.decided_at, payout.decided_by = now, actor
    if note:
        payout.note = note[:500]
    return payout
