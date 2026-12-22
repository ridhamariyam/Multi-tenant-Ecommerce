"""Tell the Ecommee team about clients billed by hand whose payment is overdue.

    python -m app.commands.missed_payments   # one pass (the scheduler runs it hourly)

Stores billed by hand pause by themselves only while FEATURE_LATE_PAUSE is on, and never
when set to never pause automatically: then the team decides.
"""

from __future__ import annotations

import asyncio

from app.core.database import AsyncSessionLocal, dispose_engine
from app.lifecycle.service import missed_payment_notices


async def missed_payments() -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        sent = await missed_payment_notices(session)
        await session.commit()
        return {"notified": sent}


async def _once() -> dict[str, int]:
    try:
        return await missed_payments()
    finally:
        await dispose_engine()


def main() -> None:
    print(asyncio.run(_once()))


if __name__ == "__main__":
    main()
