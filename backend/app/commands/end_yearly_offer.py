"""End the December 2026 yearly offer once it is over (see app.subscriptions.yearly_offer).

Run on a schedule (the scheduler runs it hourly):  python -m app.commands.end_yearly_offer
"""

from __future__ import annotations

import asyncio

from app.core.database import AsyncSessionLocal, dispose_engine
from app.subscriptions.yearly_offer import end_yearly_offer


async def end_offer() -> list[str]:
    async with AsyncSessionLocal() as session:
        changed = await end_yearly_offer(session)
    await dispose_engine()
    return changed


def main() -> None:
    print(asyncio.run(end_offer()))


if __name__ == "__main__":
    main()
