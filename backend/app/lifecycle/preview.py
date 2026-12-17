"""Private preview links: the client reviews the complete store before it is public.

A link carries a signed token (HMAC of the tenant id and an expiry). The
storefront forwards it as X-Store-Preview; the tenant resolver then serves the
store even while it is unpublished. Nothing else changes for anyone without one.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time
import uuid

from app.core.config import get_settings

PREVIEW_DAYS = 30


def _key() -> bytes:
    return hashlib.sha256(b"store-preview:" + get_settings().jwt_secret.encode()).digest()


def make_token(tenant_id: uuid.UUID, days: int = PREVIEW_DAYS, now: float | None = None) -> str:
    expires = int((now or time.time()) + days * 86400)
    body = f"{tenant_id.hex}.{expires}"
    sig = hmac.new(_key(), body.encode(), hashlib.sha256).digest()[:18]
    return f"{body}.{base64.urlsafe_b64encode(sig).decode().rstrip('=')}"


def tenant_for(token: str | None, now: float | None = None) -> uuid.UUID | None:
    """The tenant a valid, unexpired token was made for (None otherwise)."""
    if not token or token.count(".") != 2 or len(token) > 120:
        return None
    tenant_hex, expires, sig = token.split(".")
    body = f"{tenant_hex}.{expires}"
    expected = base64.urlsafe_b64encode(hmac.new(_key(), body.encode(), hashlib.sha256).digest()[:18]).decode().rstrip("=")
    if not hmac.compare_digest(expected, sig):
        return None
    try:
        if int(expires) < (now or time.time()):
            return None
        return uuid.UUID(hex=tenant_hex)
    except ValueError:
        return None
