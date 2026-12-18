"""ecommee.online's enquiry form: a business asks the Ecommee team to get in touch.

Public and tenant-free. Each enquiry becomes an item in the team inbox
(team_notifications, kind "site_enquiry") and an email to the team
(TEAM_INBOX_EMAIL, else the sending address). Spam protection: a hidden
"website" field people never fill (bots that fill it get a normal-looking
answer and nothing is saved) and a per-IP rate limit.
"""

from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.request_context import client_ip
from app.core.responses import ApiResponse, ok
from app.lifecycle import service as lifecycle
from app.lifecycle.models import NOTE_SITE_ENQUIRY
from app.notifications import email

router = APIRouter(tags=["Website"])

_PHONE = re.compile(r"^(?:\+?91)?[6-9]\d{9}$")


def _line(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


class Enquiry(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    business: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=10, max_length=20)
    sells: str = Field(min_length=1, max_length=300)
    # The honeypot: hidden from people, so only bots fill it.
    website: str | None = Field(default=None, max_length=300)

    @field_validator("name", "business", "sells")
    @classmethod
    def _text(cls, value: str) -> str:
        value = _line(value)
        if not value:
            raise ValueError("This field is required")
        return value

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str) -> str:
        digits = re.sub(r"[\s()-]", "", value)
        if not _PHONE.match(digits):
            raise ValueError("Enter a 10-digit Indian mobile number")
        return "+91" + digits[-10:]


@router.post(
    "/site/enquiries",
    response_model=ApiResponse[dict],
    status_code=201,
    summary="Send an enquiry from ecommee.online to the Ecommee team",
)
async def send_enquiry(data: Enquiry, request: Request, session: AsyncSession = Depends(get_db)) -> ApiResponse[dict]:
    settings = get_settings()
    await rate_limit.enforce(
        "site-enquiry",
        client_ip(request),
        limit=settings.site_enquiry_rate_limit_attempts,
        window_seconds=settings.site_enquiry_rate_limit_window_seconds,
    )
    message = "Thanks. We'll message you on WhatsApp soon."
    if data.website:
        return ok({"sent": True}, message=message)

    key = f"site-enquiry:{uuid.uuid4()}"
    lines = [
        f"Name: {data.name}",
        f"Business: {data.business}",
        f"Phone / WhatsApp: {data.phone}",
        f"What they sell: {data.sells}",
    ]
    await lifecycle.notify(session, NOTE_SITE_ENQUIRY, None, f"Website enquiry: {data.business}", "\n".join(lines), key=key)
    to = (settings.team_inbox_email or settings.email_from_address or "").strip()
    if to:
        wa = f"https://wa.me/{data.phone.lstrip('+')}"
        await email.enqueue(
            session,
            kind="site-enquiry",
            dedupe_key=key,
            to=to,
            subject=f"Website enquiry: {data.business}",
            text="\n".join([*lines, "", f"WhatsApp them: {wa}"]),
            html_body=email.simple_html("New enquiry from ecommee.online", lines, ("WhatsApp them", wa)),
        )
    await session.commit()
    return ok({"sent": True}, message=message)
