"""Approve partner earnings whose hold is over (see app.partners.earnings.settle).

Run on a schedule (the scheduler runs it hourly while FEATURE_PARTNERS is on):
    python -m app.commands.settle_partner_earnings
"""

from __future__ import annotations

import asyncio

from app.core.database import AsyncSessionLocal, dispose_engine
from app.partners.earnings import settle


async def settle_partner_earnings() -> int:
    async with AsyncSessionLocal() as session:
        approved = await settle(session)
    await dispose_engine()
    return approved


def main() -> None:
    print(asyncio.run(settle_partner_earnings()))


if __name__ == "__main__":
    main()
