"""Encrypt secrets brands store with the platform (e.g. their Razorpay keys).

Fernet (AES-128-CBC + HMAC-SHA256). The key is SECRETS_ENCRYPTION_KEY. Only when
ENVIRONMENT is development/test and no key is set is one derived from
JWT_SECRET, so development needs no setup; anywhere else a missing key refuses.
Encrypted values are never returned by any API.

Rotating the key: set SECRETS_ENCRYPTION_KEY to the new key and
SECRETS_ENCRYPTION_KEY_PREVIOUS to the old one. New values are written with the
new key and old values stay readable, so nothing breaks; then re-encrypt the
stored values (`python -m app.commands.rotate_secrets_key --apply`) and remove
SECRETS_ENCRYPTION_KEY_PREVIOUS.
"""

from __future__ import annotations

import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import get_settings


class SecretUnreadable(Exception):
    """The stored value was encrypted with a different key."""


def _require_key(settings) -> None:
    """The JWT-derived key is for development and tests only; never fall back elsewhere."""
    if not settings.secrets_encryption_key and not settings.is_dev_environment:
        raise RuntimeError("SECRETS_ENCRYPTION_KEY is not set; refusing to use the development fallback key.")


@lru_cache
def _fernet(key: str | None, fallback: str) -> Fernet:
    if key:
        return Fernet(key.encode())
    derived = hashlib.sha256(b"cliq-secret-box:" + fallback.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(derived))


@lru_cache
def _multi(key: str | None, fallback: str, previous: str | None) -> MultiFernet:
    keys = [_fernet(key, fallback)]
    if previous:
        keys.append(Fernet(previous.encode()))
    return MultiFernet(keys)


def _box() -> MultiFernet:
    """Encrypts with the current key; decrypts with the current or the previous one."""
    settings = get_settings()
    _require_key(settings)
    return _multi(settings.secrets_encryption_key, settings.jwt_secret, settings.secrets_encryption_key_previous)


def reencrypt(token: str) -> str:
    """The same secret, encrypted with the current key (raises SecretUnreadable if no key opens it)."""
    try:
        return _box().rotate(token.encode()).decode()
    except InvalidToken as exc:
        raise SecretUnreadable from exc


def readable_with_current_key(token: str) -> bool:
    settings = get_settings()
    _require_key(settings)
    try:
        _fernet(settings.secrets_encryption_key, settings.jwt_secret).decrypt(token.encode())
        return True
    except InvalidToken:
        return False


def encrypt(value: str) -> str:
    return _box().encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _box().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise SecretUnreadable from exc
