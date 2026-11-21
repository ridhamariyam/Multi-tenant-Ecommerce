"""Operator actions recorded at platform level (plans, settings, partners, payments).

Actions on one brand are also written to that brand's own audit log by the
caller (app.audit.service.record_platform_action).
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.subscriptions.models import PlatformAuditEvent


def _plain(value: Any) -> Any:
    """JSON-safe copy: Decimals, UUIDs and dates become strings."""
    return json.loads(json.dumps(value, default=str))


async def record_platform_event(
    session: AsyncSession,
    actor_email: str,
    action: str,
    entity_type: str,
    entity_id: str | None,
    summary: str,
    changes: dict[str, Any] | None = None,
    *,
    tenant_id: uuid.UUID | None = None,
    request: Request | None = None,
) -> PlatformAuditEvent:
    """Add one event to the caller's transaction (the caller commits)."""
    event = PlatformAuditEvent(
        actor_email=actor_email[:255],
        action=action[:80],
        entity_type=entity_type[:40],
        entity_id=entity_id[:80] if entity_id else None,
        tenant_id=tenant_id,
        summary=summary[:500],
        changes=_plain(changes or {}),
    )
    session.add(event)
    await session.flush()
    return event
