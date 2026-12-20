"""Review the email outbox before anything waiting is sent (e.g. after a provider outage).

    python -m app.commands.email_queue list                     # waiting and failed emails, no bodies
    python -m app.commands.email_queue skip ID --reason "..."   # never send this one (outdated)
    python -m app.commands.email_queue retry ID                 # a FAILED email goes back in the queue

Prints kind, age, attempts and the recipient's domain only: never the address in
full, the body or links (password-reset links are secrets). Each change is a
platform audit event.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, dispose_engine
from app.notifications.models import EmailStatus, OutboxEmail


def _row(e: OutboxEmail) -> dict:
    now = datetime.now(timezone.utc)
    return {
        "id": str(e.id), "kind": e.kind, "status": e.status, "attempts": e.attempts,
        "to_domain": e.to_address.rpartition("@")[2], "tenant_id": str(e.tenant_id) if e.tenant_id else None,
        "queued": e.created_at.isoformat(timespec="minutes"), "age_days": round((now - e.created_at).total_seconds() / 86400, 1),
        "last_error": (e.last_error or "")[:120] or None,
    }  # fmt: skip


async def _list() -> list[dict]:
    async with AsyncSessionLocal() as session:
        rows = (
            await session.scalars(
                select(OutboxEmail)
                .where(OutboxEmail.status.in_((EmailStatus.PENDING, EmailStatus.FAILED)))
                .order_by(OutboxEmail.created_at)
            )
        ).all()
        return [_row(e) for e in rows]


async def _change(email_id: str, status: str, reason: str | None) -> dict:
    from app.subscriptions.audit import record_platform_event

    async with AsyncSessionLocal() as session:
        row = await session.scalar(select(OutboxEmail).where(OutboxEmail.id == uuid.UUID(email_id)).with_for_update())
        if row is None:
            raise SystemExit(f"no email {email_id}")
        if status == EmailStatus.SKIPPED and row.status != EmailStatus.PENDING:
            raise SystemExit(f"email {email_id} is {row.status}, not PENDING")
        if status == EmailStatus.PENDING and row.status != EmailStatus.FAILED:
            raise SystemExit(f"email {email_id} is {row.status}, not FAILED")
        before = row.status
        row.status = status
        if status == EmailStatus.SKIPPED:
            row.last_error = f"skipped: {reason}"[:500]
        else:
            row.send_after = datetime.now(timezone.utc)
        await record_platform_event(
            session, "shell", f"email.{status.lower()}", "email_outbox", str(row.id),
            f"Email {row.kind} {before} -> {status}" + (f": {reason}" if reason else ""), {"kind": row.kind},
            tenant_id=row.tenant_id,
        )  # fmt: skip
        await session.commit()
        return _row(row)


async def _main(args) -> object:
    try:
        if args.action == "list":
            return await _list()
        if args.action == "skip":
            if not args.reason:
                raise SystemExit("--reason is required")
            return await _change(args.id, EmailStatus.SKIPPED, args.reason)
        return await _change(args.id, EmailStatus.PENDING, None)
    finally:
        await dispose_engine()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("list", "skip", "retry"))
    parser.add_argument("id", nargs="?")
    parser.add_argument("--reason")
    args = parser.parse_args()
    if args.action != "list" and not args.id:
        parser.error("give the email id")
    print(json.dumps(asyncio.run(_main(args)), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
