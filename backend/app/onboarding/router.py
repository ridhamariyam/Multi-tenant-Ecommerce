"""The client's side of sign-up: save answers step by step, then send them for review."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.brands.dependencies import BrandManager
from app.core.database import get_db
from app.core.exceptions import ConflictError, ValidationError
from app.core.responses import ApiResponse, ok
from app.onboarding import rules
from app.onboarding.models import DRAFT, EDITABLE, SUBMITTED, StoreApplication
from app.onboarding.schemas import ApplicationRead, ApplicationSave
from app.subscriptions.entitlements import public_plans

router = APIRouter(prefix="/brand/application", tags=["Store sign-up"])


def read(row: StoreApplication, paid: bool = False) -> ApplicationRead:
    return ApplicationRead(
        paid=paid,
        status=row.status, answers=row.answers or {}, plan_code=row.plan_code, billing_period=row.billing_period,
        review_note=row.review_note, submitted_at=row.submitted_at, live_at=row.live_at,
        missing=rules.missing(row.answers or {}, row.plan_code), product_limit=rules.product_limit(row.plan_code),
    )  # fmt: skip


async def _row(session: AsyncSession, tenant_id, *, lock: bool = False) -> StoreApplication | None:
    query = select(StoreApplication).where(StoreApplication.tenant_id == tenant_id)
    return await session.scalar(query.with_for_update() if lock else query)


@router.get("", response_model=ApiResponse[ApplicationRead | None], summary="This brand's sign-up, if it signed up on ecommee.online")
async def get_application(user: BrandManager, session: AsyncSession = Depends(get_db)):
    row = await _row(session, user.tenant_id)
    return ok(read(row, await rules.paid(session, user.tenant_id)) if row else None, message="Application")


@router.put("", response_model=ApiResponse[ApplicationRead], summary="Save answers (one or more steps)")
async def save_application(data: ApplicationSave, user: BrandManager, session: AsyncSession = Depends(get_db)):
    row = await _row(session, user.tenant_id, lock=True)
    # Only a plan on sale can be chosen; a plan chosen before it came off sale stays.
    if data.plan_code and data.plan_code != (row.plan_code if row else None):
        if data.plan_code not in {p.code for p in await public_plans(session)}:
            raise ValidationError("That plan isn't open for sign-up right now. Choose Basic.")
    if row is None:
        if await rules.established(session, user.tenant_id):
            raise ConflictError("Your store is already open. Sign in to your console to manage it.")
        row = StoreApplication(tenant_id=user.tenant_id, status=DRAFT, answers={}, billing_period="monthly")
        session.add(row)
    elif row.status not in EDITABLE:
        raise ConflictError("Your details are with our team for review and can't be changed now.")
    row.answers = {**(row.answers or {}), **data.answers}
    if data.plan_code:
        row.plan_code = data.plan_code
    if data.billing_period:
        row.billing_period = data.billing_period
    await session.commit()
    await session.refresh(row)
    return ok(read(row, await rules.paid(session, user.tenant_id)), message="Saved")


@router.post("/submit", response_model=ApiResponse[ApplicationRead], summary="Send the sign-up for review")
async def submit_application(user: BrandManager, session: AsyncSession = Depends(get_db)):
    row = await _row(session, user.tenant_id, lock=True)
    if row is None:
        raise ValidationError("Fill in your store details first.")
    if row.status not in EDITABLE:
        raise ConflictError("Your details are already with our team.")
    gaps = rules.missing(row.answers or {}, row.plan_code)
    if gaps:
        raise ValidationError("Some details are missing: " + "; ".join(gaps) + ".")
    row.status = SUBMITTED
    row.submitted_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(row)
    return ok(read(row, await rules.paid(session, user.tenant_id)), message="Sent for review")
