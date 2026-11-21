"""Shoppers' email + password accounts, one brand at a time.

- An account belongs to one brand: the email is unique per brand (a
  PASSWORD identity, unique per tenant), never globally.
- Passwords are hashed like merchants' (pwdlib's recommended hasher), at
  least 8 characters and not a common password.
- Sign-up signs the shopper in at once (they can browse and check out) and
  emails a verification link: signed (random, only its hash stored), single
  use, 24 hours. Verifying links the brand's earlier guest orders placed with
  that address; an unverified account never sees them.
- Forgot password: a single-use, 1-hour link; resetting revokes every session.
  Asking for a link answers the same whether or not the email has an account.
- Wrong email and wrong password give the same answer.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.constants import AuthProvider, CustomerTokenPurpose, UserRole, UserStatus
from app.auth.models import CustomerAuthToken, RefreshToken
from app.auth.security import hash_password, spend_dummy_verification, verify_password
from app.core.error_codes import AuthErrorCode
from app.core.exceptions import AuthenticationError, ConflictError, ValidationError
from app.notifications import email
from app.tenants.models import Tenant
from app.users.models import User, UserIdentity

VERIFY_LIFETIME = timedelta(hours=24)
RESET_LIFETIME = timedelta(hours=1)
MIN_PASSWORD_LENGTH = 8
INVALID_CREDENTIALS = "Email or password is incorrect"
INVALID_LINK = "This link is invalid or has expired. Ask for a new one."
EMAIL_TAKEN = "An account with this email already exists at this store. Sign in, or reset your password."

# Short list of the most common passwords (checked case-insensitively).
COMMON_PASSWORDS = frozenset({
    "password", "password1", "password12", "password123", "passw0rd", "12345678", "123456789", "1234567890",
    "12341234", "11111111", "00000000", "87654321", "qwerty123", "qwertyuiop", "qwerty12", "1q2w3e4r",
    "1qaz2wsx", "iloveyou", "abc12345", "abcd1234", "letmein1", "welcome1", "welcome123", "admin123",
    "sunshine", "princess", "football", "baseball", "dragon12", "monkey12", "india123", "india@123",
    "123123123", "asdfghjk", "zxcvbnm1", "trustno1", "superman", "starwars", "whatever", "changeme",
})  # fmt: skip


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_password_policy(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValidationError(
            f"Use at least {MIN_PASSWORD_LENGTH} characters.",
            details=[{"field": "password", "message": f"At least {MIN_PASSWORD_LENGTH} characters"}],
        )
    if password.strip().lower() in COMMON_PASSWORDS:
        raise ValidationError(
            "That password is too common. Choose something harder to guess.",
            details=[{"field": "password", "message": "Too common"}],
        )


def normalize_email(address: str) -> str:
    value = (address or "").strip().lower()
    local, _, domain = value.partition("@")
    if not local or "." not in domain or " " in value or len(value) > 254:
        raise ValidationError("Enter a valid email address.", details=[{"field": "email", "message": "Invalid email"}])
    return value


async def _identity(session: AsyncSession, tenant_id, provider: str, subject: str) -> UserIdentity | None:
    return await session.scalar(
        select(UserIdentity).where(
            UserIdentity.tenant_id == tenant_id, UserIdentity.provider == provider, UserIdentity.subject == subject
        )
    )


async def _store_link(session: AsyncSession, tenant: Tenant, path: str, token: str) -> str:
    from app.stores.models import Store
    from app.stores.service import store_url

    store = await session.scalar(select(Store).where(Store.tenant_id == tenant.id))
    base = store_url(store) if store else ""
    return f"{base}{path}?token={quote(token)}"


async def _brand_name(session: AsyncSession, tenant: Tenant) -> str:
    from app.stores.models import Store

    store = await session.scalar(select(Store).where(Store.tenant_id == tenant.id))
    return (store.name if store else None) or tenant.name


async def _issue_link(
    session: AsyncSession, tenant: Tenant, user: User, address: str, purpose: CustomerTokenPurpose
) -> str:
    token = secrets.token_urlsafe(32)
    lifetime = VERIFY_LIFETIME if purpose is CustomerTokenPurpose.VERIFY_EMAIL else RESET_LIFETIME
    session.add(
        CustomerAuthToken(
            tenant_id=tenant.id, user_id=user.id, purpose=purpose.value, token_hash=_hash(token), email=address,
            expires_at=datetime.now(timezone.utc) + lifetime,
        )
    )
    await session.flush()
    return token


async def send_verification(session: AsyncSession, tenant: Tenant, user: User, address: str) -> None:
    """Queue the verification email (in the brand's name). Caller commits."""
    token = await _issue_link(session, tenant, user, address, CustomerTokenPurpose.VERIFY_EMAIL)
    link = await _store_link(session, tenant, "/verify-email", token)
    brand = await _brand_name(session, tenant)
    paragraphs = [
        f"Hi {user.name or 'there'},",
        f"Thanks for creating an account at {brand}. Confirm this is your email address so we can show your orders in one place.",
        "The link works once, for 24 hours. If you did not sign up, ignore this email.",
    ]
    await email.enqueue(
        session, kind="customer-verify-email", dedupe_key=f"customer-verify:{_hash(token)}", to=address,
        subject=f"Confirm your email for {brand}", text="\n\n".join(paragraphs + [link]),
        html_body=email.simple_html("Confirm your email", paragraphs, ("Confirm my email", link)),
        tenant_id=tenant.id, from_name=brand, reply_to=tenant.contact_email,
    )  # fmt: skip


async def sign_up(session: AsyncSession, tenant: Tenant, *, address: str, password: str, name: str | None) -> User:
    """Create the account (unverified) and queue its verification email. Does not commit."""
    address = normalize_email(address)
    check_password_policy(password)
    # Unique per brand: an email sign-up, or a proven address (Google, verified sign-up).
    for provider in (AuthProvider.PASSWORD.value, AuthProvider.EMAIL.value):
        if await _identity(session, tenant.id, provider, address) is not None:
            raise ConflictError(EMAIL_TAKEN, error_code=AuthErrorCode.EMAIL_TAKEN)
    user = User(
        tenant_id=tenant.id, role=UserRole.CUSTOMER.value, status=UserStatus.ACTIVE.value, email=address,
        name=(name or "").strip() or None, password_hash=await hash_password(password), is_verified=False,
    )  # fmt: skip
    session.add(user)
    try:
        await session.flush()
        session.add(UserIdentity(tenant_id=tenant.id, user_id=user.id, provider=AuthProvider.PASSWORD.value, subject=address))
        await session.flush()
    except IntegrityError as exc:  # a simultaneous sign-up with the same email won
        await session.rollback()
        raise ConflictError(EMAIL_TAKEN, error_code=AuthErrorCode.EMAIL_TAKEN) from exc
    await send_verification(session, tenant, user, address)
    return user


async def authenticate(session: AsyncSession, tenant: Tenant, *, address: str, password: str) -> User:
    """The account for this email and password at this brand, or one generic error."""
    invalid = AuthenticationError(INVALID_CREDENTIALS, error_code=AuthErrorCode.INVALID_CREDENTIALS)
    try:
        address = normalize_email(address)
    except ValidationError:
        await spend_dummy_verification()
        raise invalid from None
    identity = await _identity(session, tenant.id, AuthProvider.PASSWORD.value, address)
    user = await session.get(User, identity.user_id) if identity else None
    if user is None or not user.password_hash or user.role != UserRole.CUSTOMER.value:
        await spend_dummy_verification()  # same time either way: no account enumeration by timing
        raise invalid
    if not await verify_password(password, user.password_hash) or not user.is_active:
        raise invalid
    return user


async def _consume(session: AsyncSession, tenant: Tenant, token: str, purpose: CustomerTokenPurpose) -> CustomerAuthToken:
    row = await session.scalar(
        select(CustomerAuthToken)
        .where(
            CustomerAuthToken.token_hash == _hash(token or ""),
            CustomerAuthToken.tenant_id == tenant.id,
            CustomerAuthToken.purpose == purpose.value,
        )
        .with_for_update()
    )
    now = datetime.now(timezone.utc)
    if row is None or row.used_at is not None or row.expires_at <= now:
        raise ValidationError(INVALID_LINK, error_code=AuthErrorCode.INVALID_LINK, details=[{"field": "token", "message": INVALID_LINK}])
    row.used_at = now
    return row


async def verify_email(session: AsyncSession, tenant: Tenant, token: str) -> tuple[User, int]:
    """Mark the address proven and attach the brand's earlier guest orders to it. Commits.

    Returns the user and how many guest orders were linked.
    """
    from app.orders.models import Order

    link = await _consume(session, tenant, token, CustomerTokenPurpose.VERIFY_EMAIL)
    user = await session.get(User, link.user_id)
    if user is None or user.tenant_id != tenant.id or (user.email or "").lower() != link.email:
        raise ValidationError(INVALID_LINK, error_code=AuthErrorCode.INVALID_LINK)
    now = datetime.now(timezone.utc)
    user.email_verified_at = user.email_verified_at or now
    user.is_verified = True
    if await _identity(session, tenant.id, AuthProvider.EMAIL.value, link.email) is None:
        session.add(UserIdentity(tenant_id=tenant.id, user_id=user.id, provider=AuthProvider.EMAIL.value, subject=link.email))
    linked = await session.execute(
        update(Order)
        .where(
            Order.tenant_id == tenant.id,
            Order.is_guest.is_(True),
            Order.customer_id != user.id,
            Order.contact_email.is_not(None),
            Order.contact_email.ilike(link.email),
        )
        .values(customer_id=user.id)
    )
    await session.commit()
    return user, int(linked.rowcount or 0)


async def request_reset(session: AsyncSession, tenant: Tenant, address: str) -> None:
    """Email a reset link if this brand has a customer with that address. Says nothing either way."""
    try:
        address = normalize_email(address)
    except ValidationError:
        return
    identity = (
        await _identity(session, tenant.id, AuthProvider.PASSWORD.value, address)
        or await _identity(session, tenant.id, AuthProvider.EMAIL.value, address)
    )
    user = await session.get(User, identity.user_id) if identity else None
    if user is None or not user.is_active or user.role != UserRole.CUSTOMER.value:
        return
    token = await _issue_link(session, tenant, user, address, CustomerTokenPurpose.RESET_PASSWORD)
    link = await _store_link(session, tenant, "/reset-password", token)
    brand = await _brand_name(session, tenant)
    paragraphs = [
        f"Hi {user.name or 'there'},",
        f"Someone (hopefully you) asked to reset the password for your {brand} account.",
        "The link works once, for one hour. If you did not ask, ignore this email: your password stays the same.",
    ]
    await email.enqueue(
        session, kind="customer-password-reset", dedupe_key=f"customer-reset:{_hash(token)}", to=address,
        subject=f"Reset your {brand} password", text="\n\n".join(paragraphs + [link]),
        html_body=email.simple_html("Reset your password", paragraphs, ("Choose a new password", link)),
        tenant_id=tenant.id, from_name=brand, reply_to=tenant.contact_email,
    )  # fmt: skip
    await session.commit()


async def reset_password(session: AsyncSession, tenant: Tenant, token: str, new_password: str) -> User:
    """Set the new password, end every other link and every session. Commits."""
    check_password_policy(new_password)
    link = await _consume(session, tenant, token, CustomerTokenPurpose.RESET_PASSWORD)
    user = await session.get(User, link.user_id)
    if user is None or user.tenant_id != tenant.id:
        raise ValidationError(INVALID_LINK, error_code=AuthErrorCode.INVALID_LINK)
    now = datetime.now(timezone.utc)
    user.password_hash = await hash_password(new_password)
    # Resetting by an emailed link proves the address, and makes it an email sign-in.
    if await _identity(session, tenant.id, AuthProvider.PASSWORD.value, link.email) is None:
        session.add(UserIdentity(tenant_id=tenant.id, user_id=user.id, provider=AuthProvider.PASSWORD.value, subject=link.email))
    await session.execute(
        update(CustomerAuthToken)
        .where(
            CustomerAuthToken.tenant_id == tenant.id,
            CustomerAuthToken.user_id == user.id,
            CustomerAuthToken.purpose == CustomerTokenPurpose.RESET_PASSWORD.value,
            CustomerAuthToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.tenant_id == tenant.id, RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await session.commit()
    return user
