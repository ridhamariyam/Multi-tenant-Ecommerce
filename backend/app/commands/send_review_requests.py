"""Send every due automatic review request, for every tenant.

Run on a schedule, e.g. hourly:  python -m app.commands.send_review_requests

Requests go out by email (queued in the outbox; sent by the emails job).
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, dispose_engine
from app.notifications.orders import EmailReviewNotifier
from app.ratings.service import ReviewRequestService
from app.subscriptions.constants import Feature
from app.subscriptions.entitlements import has_feature
from app.tenants.models import Tenant


async def send_review_requests() -> dict[str, int]:
    totals = {"sent": 0, "completed": 0}
    async with AsyncSessionLocal() as session:
        tenant_ids = (await session.scalars(select(Tenant.id).where(Tenant.closed_at.is_(None)))).all()
        for tenant_id in tenant_ids:
            if not await has_feature(session, tenant_id, Feature.REVIEW_REQUEST_EMAILS):
                continue
            result = await ReviewRequestService(session, tenant_id).dispatch_due(EmailReviewNotifier(session))
            totals["sent"] += result["sent"]
            totals["completed"] += result["completed"]
    await dispose_engine()
    return totals


def main() -> None:
    totals = asyncio.run(send_review_requests())
    print(f"Review requests: {totals['sent']} sent, {totals['completed']} closed.")


if __name__ == "__main__":
    main()
