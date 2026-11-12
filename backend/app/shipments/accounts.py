"""Each brand's own Shiprocket account (courier booking and tracking).

A brand enters its Shiprocket API user (email + password, created in the
Shiprocket panel under Settings → API) in its console. The password is
checked against Shiprocket, stored encrypted with SECRETS_ENCRYPTION_KEY and
never returned. Each brand also gets its own tracking-webhook token, so a
brand's webhook can only update that brand's shipments.

The operator's own store may keep using SHIPROCKET_EMAIL/PASSWORD +
SHIPROCKET_TENANT_ID from the environment; a brand's saved account wins.

Credentials are loaded per request/job with ``prime()`` into a context
variable that ``shiprocket.credentials()`` reads, so the provider code stays
synchronous and nothing is ever taken from a request body.
"""

from __future__ import annotations

import secrets
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone

import httpx
from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, select
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.core import secret_box
from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableError, ValidationError
from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin


class CourierAccount(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "courier_accounts"
    __table_args__ = (UniqueConstraint("tenant_id", name="uq_courier_accounts_tenant_id"),)

    provider: Mapped[str] = mapped_column(String(20), nullable=False, default="SHIPROCKET", server_default="SHIPROCKET")
    api_email: Mapped[str] = mapped_column(String(255), nullable=False)
    api_password_encrypted: Mapped[str] = mapped_column(String(500), nullable=False)
    webhook_token_encrypted: Mapped[str] = mapped_column(String(500), nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", name="fk_courier_accounts_updated_by_users", ondelete="SET NULL"),
        nullable=True,
    )


# tenant id -> (email, password) for the brands primed in this request/job.
_primed: ContextVar[dict[uuid.UUID, tuple[str, str]] | None] = ContextVar("courier_accounts", default=None)


def primed(tenant_id: uuid.UUID | None) -> tuple[str, str] | None:
    loaded = _primed.get()
    return loaded.get(tenant_id) if loaded and tenant_id is not None else None


async def account_for(session: AsyncSession, tenant_id: uuid.UUID) -> CourierAccount | None:
    return await session.scalar(select(CourierAccount).where(CourierAccount.tenant_id == tenant_id))


async def prime(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    """Make this brand's saved Shiprocket login available to the provider client."""
    account = await account_for(session, tenant_id)
    if account is None:
        return
    loaded = dict(_primed.get() or {})
    loaded[tenant_id] = (account.api_email, secret_box.decrypt(account.api_password_encrypted))
    _primed.set(loaded)


def webhook_token(account: CourierAccount) -> str:
    return secret_box.decrypt(account.webhook_token_encrypted)


async def check_login(email: str, password: str) -> None:
    """Refuse credentials Shiprocket does not accept (before anything is saved)."""
    settings = get_settings()
    try:
        async with httpx.AsyncClient(base_url=settings.shiprocket_api_url.rstrip("/"), timeout=15) as client:
            response = await client.post("/auth/login", json={"email": email, "password": password})
    except httpx.HTTPError as exc:
        raise ServiceUnavailableError("Shiprocket could not be reached. Try again shortly.") from exc
    if response.status_code in (400, 401, 403, 422):
        raise ValidationError(
            "Shiprocket did not accept this API user. Create one in Shiprocket → Settings → API "
            "(it is not your panel login) and paste its email and password.",
            details=[{"field": "password", "message": "Rejected by Shiprocket"}],
        )
    if response.status_code != 200:
        raise ServiceUnavailableError("Shiprocket could not check the login right now. Try again shortly.")


async def save_account(
    session: AsyncSession, tenant_id: uuid.UUID, *, email: str, password: str | None, user_id: uuid.UUID | None
) -> CourierAccount:
    email = email.strip().lower()
    account = await account_for(session, tenant_id)
    if not password or not password.strip():
        if account is None or account.api_email != email:
            raise ValidationError(
                "Enter the API user's password.", details=[{"field": "password", "message": "Required"}]
            )
        plain = secret_box.decrypt(account.api_password_encrypted)
    else:
        plain = password.strip()
    await check_login(email, plain)
    if account is None:
        account = CourierAccount(
            tenant_id=tenant_id, api_email=email, api_password_encrypted="",
            webhook_token_encrypted=secret_box.encrypt(secrets.token_urlsafe(32)),
        )  # fmt: skip
    account.api_email = email
    account.api_password_encrypted = secret_box.encrypt(plain)
    account.verified_at = datetime.now(timezone.utc)
    account.updated_by_id = user_id
    session.add(account)
    await session.commit()
    await session.refresh(account)
    return account


async def delete_account(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    account = await account_for(session, tenant_id)
    if account is not None:
        await session.delete(account)
        await session.commit()
