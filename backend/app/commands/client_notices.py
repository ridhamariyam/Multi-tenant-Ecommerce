"""Queue Ecommee's account emails to brand owners: trial ending, renewal due,
payment overdue, products used up and last month's order summary.

    python -m app.commands.client_notices   # one pass (the scheduler runs it hourly)
"""

from __future__ import annotations

import asyncio

from app.core.database import AsyncSessionLocal, dispose_engine
from app.notifications.client_notices import queue_account_notices


async def client_notices() -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        return {"queued": await queue_account_notices(session)}


async def _once() -> dict[str, int]:
    try:
        return await client_notices()
    finally:
        await dispose_engine()


def main() -> None:
    print(asyncio.run(_once()))


if __name__ == "__main__":
    main()
