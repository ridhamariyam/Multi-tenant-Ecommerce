"""Rotating SECRETS_ENCRYPTION_KEY: old values stay readable until re-encrypted."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet

from app.core import secret_box

OLD = Fernet.generate_key().decode()
NEW = Fernet.generate_key().decode()


def use_keys(monkeypatch, key, previous=None, dev=True):
    settings = SimpleNamespace(
        secrets_encryption_key=key, secrets_encryption_key_previous=previous, jwt_secret="j" * 40, is_dev_environment=dev
    )
    monkeypatch.setattr(secret_box, "get_settings", lambda: settings)


def test_a_value_under_the_old_key_reads_during_rotation_and_reencrypts_under_the_new(monkeypatch):
    use_keys(monkeypatch, OLD)
    token = secret_box.encrypt("rzp-secret")

    use_keys(monkeypatch, NEW)
    with pytest.raises(secret_box.SecretUnreadable):
        secret_box.decrypt(token)

    use_keys(monkeypatch, NEW, previous=OLD)
    assert secret_box.decrypt(token) == "rzp-secret"
    assert not secret_box.readable_with_current_key(token)
    rotated = secret_box.reencrypt(token)
    assert secret_box.readable_with_current_key(rotated)

    use_keys(monkeypatch, NEW)
    assert secret_box.decrypt(rotated) == "rzp-secret"


def test_new_values_are_written_with_the_new_key(monkeypatch):
    use_keys(monkeypatch, NEW, previous=OLD)
    token = secret_box.encrypt("x")
    use_keys(monkeypatch, NEW)
    assert secret_box.decrypt(token) == "x"


def test_a_value_neither_key_opens_is_reported(monkeypatch):
    use_keys(monkeypatch, Fernet.generate_key().decode())
    token = secret_box.encrypt("x")
    use_keys(monkeypatch, NEW, previous=OLD)
    with pytest.raises(secret_box.SecretUnreadable):
        secret_box.reencrypt(token)


def test_the_jwt_derived_key_is_used_only_in_development(monkeypatch):
    use_keys(monkeypatch, None, dev=True)
    assert secret_box.decrypt(secret_box.encrypt("x")) == "x"
    use_keys(monkeypatch, None, dev=False)
    with pytest.raises(RuntimeError, match="SECRETS_ENCRYPTION_KEY is not set"):
        secret_box.encrypt("x")
