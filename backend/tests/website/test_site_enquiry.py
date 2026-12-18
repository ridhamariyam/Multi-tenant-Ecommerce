"""ecommee.online's enquiry form: team inbox + team email, honeypot, per-IP limit."""

from __future__ import annotations

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.core import cache
from app.core.config import get_settings
from app.lifecycle.models import TeamNotification
from app.notifications.models import OutboxEmail


@pytest_asyncio.fixture(autouse=True, loop_scope="session")
async def _fresh_limit():
    """Each test starts with an unused per-IP allowance."""
    redis = cache.get_redis()
    keys = [key async for key in redis.scan_iter(match="*site-enquiry*")]
    if keys:
        await redis.delete(*keys)


FORM = {"name": "Ayesha", "business": "Noor Modest Wear", "phone": "98470 12345", "sells": "Abayas and hijabs"}


async def test_an_enquiry_reaches_the_team_inbox_and_email(client, session, monkeypatch):
    monkeypatch.setattr(get_settings(), "team_inbox_email", "team@example.com")
    response = await client.post("/api/v1/site/enquiries", json=FORM)
    assert response.status_code == 201, response.text

    note = (await session.scalars(select(TeamNotification))).one()
    assert note.kind == "site_enquiry" and note.tenant_id is None
    assert note.title == "Website enquiry: Noor Modest Wear"
    assert "Phone / WhatsApp: +919847012345" in note.body and "Abayas and hijabs" in note.body

    mail = (await session.scalars(select(OutboxEmail))).one()
    assert mail.kind == "site-enquiry" and mail.to_address == "team@example.com"
    assert "wa.me/919847012345" in mail.text_body


async def test_team_email_is_sent_even_when_only_client_emails_are_allowed(client, session, monkeypatch):
    monkeypatch.setattr(get_settings(), "email_audience", "clients")
    assert (await client.post("/api/v1/site/enquiries", json=FORM)).status_code == 201
    assert (await session.scalars(select(OutboxEmail))).one().kind == "site-enquiry"


async def test_the_honeypot_saves_nothing_but_looks_like_success(client, session):
    response = await client.post("/api/v1/site/enquiries", json={**FORM, "website": "http://spam.example"})
    assert response.status_code == 201
    assert (await session.scalars(select(TeamNotification))).all() == []
    assert (await session.scalars(select(OutboxEmail))).all() == []


@pytest.mark.parametrize(
    "field,value",
    [("phone", "12345"), ("phone", "0123456789"), ("name", "   "), ("sells", ""), ("business", "x" * 121)],
)
async def test_bad_answers_are_refused(client, session, field, value):
    response = await client.post("/api/v1/site/enquiries", json={**FORM, field: value})
    assert response.status_code == 422
    assert (await session.scalars(select(TeamNotification))).all() == []


async def test_one_ip_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "site_enquiry_rate_limit_attempts", 2)
    codes = [(await client.post("/api/v1/site/enquiries", json=FORM)).status_code for _ in range(3)]
    assert codes == [201, 201, 429]
