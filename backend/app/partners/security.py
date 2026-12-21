"""Partner session tokens: their own type, so they never work as merchant or brand tokens (or the reverse).

The access token is short-lived. The refresh token carries the partner's
token_version: a password change or a suspension bumps it, and every older
refresh token stops working.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt

from app.core.config import get_settings
from app.core.error_codes import AuthErrorCode
from app.core.exceptions import AuthenticationError

PartnerTokenType = Literal["partner_access", "partner_refresh", "partner_setup"]
ACCESS_MINUTES = 30
REFRESH_DAYS = 14
# A partner the team added chooses a password (and accepts the terms) with this link, once.
SETUP_DAYS = 7


def _secret(token_type: PartnerTokenType) -> str:
    settings = get_settings()
    return settings.jwt_secret if token_type == "partner_access" else settings.jwt_refresh_secret


def create_partner_token(partner_id: uuid.UUID, token_version: int, token_type: PartnerTokenType) -> str:
    now = datetime.now(timezone.utc)
    lifetime = (
        timedelta(minutes=ACCESS_MINUTES) if token_type == "partner_access"
        else timedelta(days=SETUP_DAYS) if token_type == "partner_setup" else timedelta(days=REFRESH_DAYS)
    )  # fmt: skip
    claims = {
        "sub": str(partner_id),
        "type": token_type,
        "ver": token_version,
        "iat": int(now.timestamp()),
        "exp": int((now + lifetime).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(claims, _secret(token_type), algorithm=get_settings().jwt_algorithm)


def decode_partner_token(token: str, *, expected_type: PartnerTokenType) -> tuple[uuid.UUID, int]:
    """(partner id, token version) from a valid token of the expected type."""
    try:
        claims = jwt.decode(token, _secret(expected_type), algorithms=[get_settings().jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Token has expired", error_code=AuthErrorCode.TOKEN_EXPIRED) from exc
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid authentication token", error_code=AuthErrorCode.INVALID_TOKEN) from exc
    if claims.get("type") != expected_type or "tenant_id" in claims:
        raise AuthenticationError("Invalid authentication token", error_code=AuthErrorCode.INVALID_TOKEN)
    try:
        return uuid.UUID(str(claims.get("sub"))), int(claims.get("ver", -1))
    except (TypeError, ValueError) as exc:
        raise AuthenticationError("Invalid authentication token", error_code=AuthErrorCode.INVALID_TOKEN) from exc
