"""A Classic store's own design: the words, pictures and links of its header, home and footer.

The storefront draws a Classic store from its code template (storefront
src/clients/...). Once the brand saves a design in the console, the published
design replaces that template's content; a draft is seen only through a signed
preview link (the console's live preview). One row per brand.

Content is the storefront's SizeDemo document as JSON. It is checked here for
size and safety (every link and picture address is a relative path, https or
a contact scheme), not for layout: the console only edits values.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, UniqueConstraint, select
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.brands.dependencies import BrandManager
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AuthenticationError, ValidationError
from app.core.responses import ApiResponse, ok
from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin
from app.tenants.resolver import CurrentTenant

MAX_BYTES = 300_000
MAX_TEXT = 2_000
MAX_DEPTH = 12
PREVIEW_MINUTES = 120
PREVIEW_TYPE = "design_preview"
# Keys whose value is an address (a link or a picture).
URL_KEYS = frozenset({"href", "link", "src", "image", "mobile", "logo", "poster", "video", "hover"})
SAFE_SCHEMES = ("https://", "mailto:", "tel:")
# The store's colours (the "skin"): only #rgb / #rrggbb, so they can't carry CSS or an address.
COLOUR = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})")


class StoreDesign(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "store_designs"

    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_store_designs_tenant"),
        UniqueConstraint("tenant_id", "id", name="uq_store_designs_tenant_id_id"),
        CheckConstraint("(draft IS NULL) = (draft_updated_at IS NULL)", name="draft_has_timestamp"),
        CheckConstraint("(published IS NULL) = (published_at IS NULL)", name="published_has_timestamp"),
    )

    published: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    draft: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    draft_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


# ---------------------------------------------------------------- checking content


def _safe_url(value: str) -> bool:
    value = value.strip()
    if value == "":
        return True
    if value.startswith("/") and not value.startswith("//"):
        return True
    return value.lower().startswith(SAFE_SCHEMES)


def check_content(content: Any) -> dict[str, Any]:
    """The design document, or ValidationError naming the first problem."""
    import json

    if not isinstance(content, dict) or not isinstance(content.get("home"), list) or not isinstance(content.get("header"), dict):
        raise ValidationError("The design must have a header and home blocks.")
    if len(json.dumps(content, ensure_ascii=False).encode()) > MAX_BYTES:
        raise ValidationError("The design is too large.")

    def walk(value: Any, key: str, path: str, depth: int) -> None:
        if depth > MAX_DEPTH:
            raise ValidationError(f"{path}: nested too deeply.")
        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, str(k), f"{path}.{k}", depth + 1)
        elif isinstance(value, list):
            for i, v in enumerate(value):
                walk(v, key, f"{path}[{i}]", depth + 1)
        elif isinstance(value, str):
            if len(value) > MAX_TEXT:
                raise ValidationError(f"{path}: text is too long (at most {MAX_TEXT} characters).")
            if key in URL_KEYS and not _safe_url(value):
                raise ValidationError(f"{path}: use a link starting with / or https://.")
        elif value is not None and not isinstance(value, (bool, int, float)):
            raise ValidationError(f"{path}: not allowed.")

    skin = content.get("skin")
    if skin is not None:
        if not isinstance(skin, dict):
            raise ValidationError("design.skin: must be a set of colours.")
        for name, colour in skin.items():
            if not isinstance(colour, str) or not COLOUR.fullmatch(colour):
                raise ValidationError(f"design.skin.{name}: use a colour like #5F259F.")
    rest = {k: v for k, v in content.items() if k != "skin"}
    walk(rest, "", "design", 0)
    return content


# ---------------------------------------------------------------- preview links


def preview_token(tenant_id: uuid.UUID) -> tuple[str, datetime]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=PREVIEW_MINUTES)
    claims = {"type": PREVIEW_TYPE, "tenant_id": str(tenant_id), "iat": int(now.timestamp()), "exp": int(expires.timestamp())}
    return jwt.encode(claims, settings.jwt_secret, algorithm=settings.jwt_algorithm), expires


def preview_allowed(token: str | None, tenant_id: uuid.UUID) -> bool:
    if not token:
        return False
    settings = get_settings()
    try:
        claims = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError:
        return False
    return claims.get("type") == PREVIEW_TYPE and claims.get("tenant_id") == str(tenant_id)


# ---------------------------------------------------------------- API


class DesignRead(BaseModel):
    draft: dict[str, Any] | None
    published: dict[str, Any] | None
    draft_updated_at: datetime | None
    published_at: datetime | None


class DesignWrite(BaseModel):
    content: dict[str, Any]


class PreviewRead(BaseModel):
    token: str
    expires_at: datetime


def _read(row: StoreDesign | None) -> DesignRead:
    if row is None:
        return DesignRead(draft=None, published=None, draft_updated_at=None, published_at=None)
    return DesignRead(draft=row.draft, published=row.published, draft_updated_at=row.draft_updated_at, published_at=row.published_at)


async def _row(session: AsyncSession, tenant_id: uuid.UUID, *, lock: bool = False) -> StoreDesign | None:
    query = select(StoreDesign).where(StoreDesign.tenant_id == tenant_id)
    return await session.scalar(query.with_for_update() if lock else query)


router = APIRouter(prefix="/brand/design", tags=["Brand Store Design"])
storefront_router = APIRouter(prefix="/storefront", tags=["Storefront-Store"])


@router.get("", response_model=ApiResponse[DesignRead], summary="The store's design: draft and published")
async def get_design(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    return ok(_read(await _row(session, tenant.id)), message="Store design")


@router.put("/draft", response_model=ApiResponse[DesignRead], summary="Save the draft (shoppers don't see it)")
async def save_draft(data: DesignWrite, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    content = check_content(data.content)
    row = await _row(session, tenant.id, lock=True)
    if row is None:
        row = StoreDesign(tenant_id=tenant.id)
        session.add(row)
    row.draft, row.draft_updated_at, row.updated_by_user_id = content, datetime.now(timezone.utc), user.id
    await session.commit()
    return ok(_read(row), message="Draft saved")


@router.delete("/draft", response_model=ApiResponse[DesignRead], summary="Discard the draft")
async def discard_draft(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    row = await _row(session, tenant.id, lock=True)
    if row is not None:
        row.draft, row.draft_updated_at = None, None
        await session.commit()
    return ok(_read(row), message="Draft discarded")


@router.post("/publish", response_model=ApiResponse[DesignRead], summary="Publish the draft: shoppers see it now")
async def publish(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    from app.audit.service import record_activity

    row = await _row(session, tenant.id, lock=True)
    if row is None or row.draft is None:
        raise ValidationError("There are no changes to publish.")
    now = datetime.now(timezone.utc)
    row.published, row.published_at = row.draft, now
    row.draft, row.draft_updated_at, row.updated_by_user_id = None, None, user.id
    await record_activity(session, user, "store.design_published", "store_design", row.id, summary="Store design published", commit=False)
    await session.commit()
    return ok(_read(row), message="Published")


@router.delete("", response_model=ApiResponse[DesignRead], summary="Go back to the store's original design")
async def reset(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    row = await _row(session, tenant.id, lock=True)
    if row is not None:
        await session.delete(row)
        await session.commit()
    return ok(_read(None), message="Back to the original design")


@router.post("/preview", response_model=ApiResponse[PreviewRead], summary="A link token that shows the draft on the storefront")
async def preview(tenant: CurrentTenant, user: BrandManager):
    token, expires = preview_token(tenant.id)
    return ok(PreviewRead(token=token, expires_at=expires), message="Preview")


@storefront_router.get("/design", response_model=ApiResponse[dict | None], summary="The store's published design (or draft, with a preview token)")
async def storefront_design(
    tenant: CurrentTenant, response: Response, session: AsyncSession = Depends(get_db),
    x_design_preview: str | None = Header(default=None),
):  # fmt: skip
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Host, X-Design-Preview"
    previewing = x_design_preview is not None
    if previewing and not preview_allowed(x_design_preview, tenant.id):
        raise AuthenticationError("This preview link has expired. Open the preview again from your console.")
    row = await _row(session, tenant.id)
    if row is None:
        return ok(None, message="No saved design")
    if previewing and row.draft is not None:
        return ok(row.draft, message="Draft design")
    return ok(row.published, message="Published design")
