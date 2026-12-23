"""Merchant password links by email: reset (1 hour) and first-time set (7 days), single use."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import hash_password, verify_password
from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.merchants.models import MerchantAccount, MerchantRefreshToken
from app.notifications import email
from app.notifications.models import MerchantPasswordReset

TOKEN_LIFETIME = timedelta(hours=1)
INVITE_LIFETIME = timedelta(days=7)
WRONG_PASSWORD = "Your current password is not right."
INVALID_LINK = "This reset link is invalid or has expired. Ask for a new one."


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def request_reset(session: AsyncSession, address: str) -> None:
    """Email a reset link if the account exists. Says nothing either way."""
    account = await session.scalar(
        select(MerchantAccount).where(MerchantAccount.email == address.strip().lower())
    )
    if account is None or account.status != "ACTIVE":
        return
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    session.add(MerchantPasswordReset(account_id=account.id, token_hash=_hash(token), expires_at=now + TOKEN_LIFETIME))
    link = f"{get_settings().console_base_url}/reset-password?token={quote(token)}"
    paragraphs = [
        f"Hi {account.name or 'there'},",
        "Someone (hopefully you) asked to reset the password for your Ecommee merchant account.",
        "The link works once, for one hour. If you did not ask, ignore this email: your password stays the same.",
    ]
    await email.enqueue(
        session,
        kind="merchant-password-reset",
        dedupe_key=f"merchant-password-reset:{_hash(token)}",
        to=account.email,
        subject="Reset your password",
        text="\n\n".join(paragraphs + [link]),
        html_body=email.ecommee_html("Reset your password", paragraphs, ("Choose a new password", link)),
    )
    await session.commit()


def _invite_link(session: AsyncSession, account: MerchantAccount) -> tuple[str, str]:
    """A one-time set-your-password link, valid for 7 days. Adds to the caller's transaction."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    session.add(MerchantPasswordReset(account_id=account.id, token_hash=_hash(token), expires_at=now + INVITE_LIFETIME))
    return token, f"{get_settings().console_base_url}/reset-password?token={quote(token)}"


def set_password_link(session: AsyncSession, account: MerchantAccount) -> str:
    """The link alone, for an email that carries it itself (the team's ready-for-review email)."""
    return _invite_link(session, account)[1]


async def invite(session: AsyncSession, account: MerchantAccount, store_name: str, *, intro: str | None = None) -> str:
    """Email a set-your-password link to an account the platform team made. Returns the link.

    intro: the first line, when the store is not built yet. Adds to the
    caller's transaction (the caller commits). Nobody knows the
    account's first password, so this link is how its owner gets in.
    """
    token, link = _invite_link(session, account)
    paragraphs = [
        f"Hi {account.name or 'there'},",
        intro or f"Your online store {store_name} is ready on Ecommee.",
        "Choose your password with the button below, then sign in with this email address. "
        "The link works once, for 7 days. You can change your password later from your dashboard (Profile).",
    ]
    await email.enqueue(
        session,
        kind="merchant-invite",
        dedupe_key=f"merchant-invite:{_hash(token)}",
        to=account.email,
        subject=f"{store_name}: choose your password" if intro else f"Your store {store_name} is ready: choose your password",
        text="\n\n".join(paragraphs + [link]),
        html_body=email.ecommee_html("Choose your password" if intro else "Your store is ready", paragraphs, ("Choose your password", link)),
    )
    return link


async def change_password(
    session: AsyncSession, account: MerchantAccount, current: str, new_password: str, keep_refresh_token: str | None
) -> None:
    """A signed-in owner changes their password; their other sessions end."""
    if not await verify_password(current, account.password_hash):
        raise ValidationError(WRONG_PASSWORD, details=[{"field": "current_password", "message": WRONG_PASSWORD}])
    now = datetime.now(timezone.utc)
    account.password_hash = await hash_password(new_password)
    await session.execute(
        update(MerchantPasswordReset)
        .where(MerchantPasswordReset.account_id == account.id, MerchantPasswordReset.used_at.is_(None))
        .values(used_at=now)
    )
    others = update(MerchantRefreshToken).where(
        MerchantRefreshToken.account_id == account.id, MerchantRefreshToken.revoked_at.is_(None)
    )
    if keep_refresh_token:
        from app.auth.security import hash_refresh_token

        others = others.where(MerchantRefreshToken.token_hash != hash_refresh_token(keep_refresh_token))
    await session.execute(others.values(revoked_at=now))
    await session.commit()


async def reset_password(session: AsyncSession, token: str, new_password: str) -> None:
    now = datetime.now(timezone.utc)
    reset = await session.scalar(
        select(MerchantPasswordReset).where(MerchantPasswordReset.token_hash == _hash(token)).with_for_update()
    )
    if reset is None or reset.used_at is not None or reset.expires_at <= now:
        raise ValidationError(INVALID_LINK, details=[{"field": "token", "message": INVALID_LINK}])
    account = await session.get(MerchantAccount, reset.account_id)
    if account is None:
        raise ValidationError(INVALID_LINK, details=[{"field": "token", "message": INVALID_LINK}])
    account.password_hash = await hash_password(new_password)
    reset.used_at = now
    # Every other reset link and every signed-in session ends now.
    await session.execute(
        update(MerchantPasswordReset)
        .where(MerchantPasswordReset.account_id == account.id, MerchantPasswordReset.used_at.is_(None))
        .values(used_at=now)
    )
    await session.execute(
        update(MerchantRefreshToken)
        .where(MerchantRefreshToken.account_id == account.id, MerchantRefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await session.commit()
