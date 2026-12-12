"""Give referral rewards that are due (see app.subscriptions.referrals).

Run on a schedule (the scheduler runs it hourly):  python -m app.commands.settle_referrals
"""

from __future__ import annotations

import asyncio

from app.core.database import AsyncSessionLocal, dispose_engine
from app.subscriptions.referrals import settle


async def settle_referrals() -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        counts = await settle(session)
    await dispose_engine()
    return counts


def main() -> None:
    print(asyncio.run(settle_referrals()))


if __name__ == "__main__":
    main()
