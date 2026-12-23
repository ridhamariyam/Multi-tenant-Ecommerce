"""Sending through MSG91. Everything MSG91-specific about sending is in this file.

The webhook fields are from MSG91's help page. The send body below follows MSG91's
"Send WhatsApp Template" API but its reference page could not be read while this was
written: confirm it with one message to the team's own number before switching on
(python -m app.commands.whatsapp_test).

WHATSAPP_PROVIDER=mock is the stand-in: it sends nothing. Production refuses it.
"""

from __future__ import annotations

import logging
import uuid

import httpx

from app.core.config import get_settings
from app.whatsapp.templates import TEMPLATES

log = logging.getLogger(__name__)
URL = "https://api.msg91.com/api/v5/whatsapp/whatsapp-outbound-message/bulk/"


class NotSent(Exception):
    """The provider refused it: it certainly was not sent."""

    def __init__(self, reason: str, *, retry: bool = False) -> None:
        super().__init__(reason)
        self.reason, self.retry = reason, retry


class Unknown(Exception):
    """No clear answer: it may have been sent, so it is never sent again."""


def ready() -> bool:
    s = get_settings()
    return s.whatsapp_provider == "mock" or bool(s.whatsapp_provider == "msg91" and s.msg91_auth_key and s.msg91_whatsapp_number)


def body(template: str, phone: str, params: list[str], link_code: str | None) -> dict:
    t, s = TEMPLATES[template], get_settings()
    components = {f"body_{i}": {"type": "text", "value": value} for i, value in enumerate(params, 1)}
    if t.button and link_code:
        components["button_1"] = {"subtype": "url", "type": "text", "value": link_code}
    return {
        "integrated_number": s.msg91_whatsapp_number,
        "content_type": "template",
        "payload": {
            "messaging_product": "whatsapp",
            "type": "template",
            "template": {
                "name": t.name,
                "language": {"code": "en", "policy": "deterministic"},
                "namespace": s.msg91_whatsapp_namespace,
                "to_and_components": [{"to": [phone.lstrip("+")], "components": components}],
            },
        },
    }


async def send(template: str, phone: str, params: list[str], link_code: str | None) -> str:
    """MSG91's id for the request."""
    s = get_settings()
    if s.whatsapp_provider == "mock":
        return f"mock-{uuid.uuid4().hex}"
    try:
        async with httpx.AsyncClient(timeout=s.msg91_timeout_seconds) as client:
            r = await client.post(URL, json=body(template, phone, params, link_code), headers={"authkey": s.msg91_auth_key or ""})
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:  # never reached MSG91
        raise NotSent("MSG91 could not be reached", retry=True) from exc
    except httpx.HTTPError as exc:
        raise Unknown(type(exc).__name__) from exc
    if r.status_code == 429:
        raise NotSent("MSG91 is busy", retry=True)
    if r.status_code >= 500:
        raise Unknown(f"MSG91 answered {r.status_code}")
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400 or data.get("hasError") or str(data.get("status")) in ("fail", "error"):
        raise NotSent(str(data.get("errors") or data.get("message") or f"MSG91 answered {r.status_code}")[:300])
    return str(data.get("request_id") or data.get("requestId") or "")[:120]
