"""Resend delivery (HTTPS API, used in production since Railway blocks SMTP): the payload,
the idempotency key, and failure handling (bad key, unverified domain, rate limit, refused
recipient, outage), with the outbox's queue and retries unchanged."""

from __future__ import annotations

import json

import httpx
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.notifications import email
from app.notifications.models import EmailStatus, OutboxEmail


@pytest.fixture
def resend(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "resend_api_key", "re_test_key")
    monkeypatch.setattr(settings, "resend_min_interval_seconds", 0)
    monkeypatch.setattr(settings, "email_from_address", "no-reply@mail.ecommee.online")
    monkeypatch.setattr(settings, "email_from_name", "Ecommee")
    state = {"requests": [], "answers": []}

    def handler(request: httpx.Request) -> httpx.Response:
        state["requests"].append(request)
        if state["answers"]:
            status, body = state["answers"].pop(0)
            return httpx.Response(status, json=body)
        return httpx.Response(200, json={"id": f"re_{len(state['requests'])}"})

    def transport():
        client = httpx.Client(
            transport=httpx.MockTransport(handler), base_url="https://api.resend.test",
            headers={"Authorization": "Bearer re_test_key"},
        )  # fmt: skip
        return email.ResendTransport(client=client)

    monkeypatch.setattr(email, "open_transport", transport)
    return state


async def _queue(session, n: int = 1, kind: str = "account-created") -> None:
    for i in range(n):
        await email.enqueue(
            session, kind=kind, dedupe_key=f"r-{i}", to=f"owner{i}@example.net", subject=f"Welcome {i}",
            text=f"Hello {i}", html_body=email.simple_html("Welcome", [f"Hello {i}"]), reply_to="support@ecommee.online",
        )  # fmt: skip
    await session.commit()


async def _rows(session):
    session.expire_all()
    return (await session.scalars(select(OutboxEmail).order_by(OutboxEmail.subject))).all()


def test_resend_is_chosen_when_its_key_is_set(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "smtp_host", "smtp.gmail.com")
    monkeypatch.setattr(settings, "resend_api_key", None)
    assert email.provider() == "smtp"
    monkeypatch.setattr(settings, "resend_api_key", "re_x")
    assert email.provider() == "resend" and email.is_configured()


async def test_emails_go_through_resend_with_text_html_and_an_idempotency_key(session, resend):
    await _queue(session, 2)

    result = await email.send_due(session)

    assert result == {"sent": 2, "failed": 0, "retrying": 0}
    rows = await _rows(session)
    assert [r.status for r in rows] == [EmailStatus.SENT, EmailStatus.SENT]
    first = resend["requests"][0]
    body = json.loads(first.content)
    assert first.url.path == "/emails"
    assert body["from"] == "Ecommee <no-reply@mail.ecommee.online>" and body["to"] == ["owner0@example.net"]
    assert body["subject"] == "Welcome 0" and body["text"].strip() == "Hello 0" and "<h1" in body["html"]
    assert body["reply_to"] == "support@ecommee.online"
    assert first.headers["Idempotency-Key"] == f"outbox-{rows[0].id}"


@pytest.mark.parametrize(
    "status,name",
    [(401, "missing_api_key"), (403, "validation_error"), (429, "rate_limit_exceeded"), (429, "daily_quota_exceeded"), (503, "internal_server_error")],
)
async def test_provider_wide_errors_keep_every_email_queued(session, resend, status, name):
    await _queue(session, 3)
    resend["answers"].append((status, {"name": name, "message": "no"}))

    with pytest.raises(email.EmailProviderError, match="Resend provider unavailable"):
        await email.send_due(session)

    rows = await _rows(session)
    assert [(r.status, r.attempts) for r in rows] == [(EmailStatus.PENDING, 0)] * 3
    assert len(resend["requests"]) == 1  # the batch stops at the first provider error


async def test_a_refused_message_fails_that_email_only(session, resend):
    await _queue(session, 2)
    resend["answers"].append((422, {"name": "validation_error", "message": "Invalid `to` field."}))

    result = await email.send_due(session)

    rows = await _rows(session)
    assert result["sent"] == 1 and result["failed"] == 1
    assert rows[0].status == EmailStatus.FAILED and "422" in rows[0].last_error
    assert rows[1].status == EmailStatus.SENT


async def test_a_concurrent_send_of_the_same_email_is_retried_later(session, resend):
    await _queue(session, 1)
    resend["answers"].append((409, {"name": "concurrent_idempotent_requests", "message": "busy"}))

    result = await email.send_due(session)

    [row] = await _rows(session)
    assert result["retrying"] == 1 and row.status == EmailStatus.PENDING and row.attempts == 1


async def test_resend_unreachable_keeps_emails_queued(session, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "resend_api_key", "re_test_key")

    def down(request):
        raise httpx.ConnectError("unreachable")

    monkeypatch.setattr(
        email, "open_transport",
        lambda: email.ResendTransport(client=httpx.Client(transport=httpx.MockTransport(down), base_url="https://x.test")),
    )  # fmt: skip
    await _queue(session, 2)

    with pytest.raises(email.EmailProviderError):
        await email.send_due(session)

    assert [(r.status, r.attempts) for r in await _rows(session)] == [(EmailStatus.PENDING, 0)] * 2


async def test_the_same_outbox_email_always_carries_the_same_key(session, resend):
    """A retry after a timeout reuses the key, so Resend delivers it once."""
    await _queue(session, 1)
    [row] = await _rows(session)
    transport = email.open_transport()

    transport.send(email._build(row))
    transport.send(email._build(row))

    keys = {r.headers["Idempotency-Key"] for r in resend["requests"]}
    assert keys == {f"outbox-{row.id}"}


async def test_reset_emails_whose_link_expired_are_skipped_not_sent(session, resend):
    """After an outage, a password-reset link older than its 1 hour is dead: never sent."""
    from datetime import datetime, timedelta, timezone

    for kind, key, age in (
        ("merchant-password-reset", "old-reset", timedelta(hours=2)),
        ("merchant-password-reset", "new-reset", timedelta(minutes=5)),
        ("customer-password-reset", "old-customer", timedelta(hours=3)),
        ("account-created", "old-welcome", timedelta(days=2)),
    ):
        await email.enqueue(session, kind=kind, dedupe_key=key, to=f"{key}@example.net", subject=key, text="x")
        await session.flush()
        row = await session.scalar(select(OutboxEmail).where(OutboxEmail.dedupe_key == key))
        row.created_at = datetime.now(timezone.utc) - age
    await session.commit()

    result = await email.send_due(session)

    rows = {r.dedupe_key: r.status for r in await _rows(session)}
    assert rows == {
        "old-reset": EmailStatus.SKIPPED, "old-customer": EmailStatus.SKIPPED,
        "new-reset": EmailStatus.SENT, "old-welcome": EmailStatus.SENT,
    }
    assert result["skipped_expired"] == 2 and result["sent"] == 2
    assert {json.loads(r.content)["subject"] for r in resend["requests"]} == {"new-reset", "old-welcome"}
