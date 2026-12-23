"""Own domains: look up expiry dates and remind owners to renew with their domain company.

    python -m app.commands.domain_expiry   # one pass (the scheduler runs it hourly)
"""

from __future__ import annotations

import asyncio

from app.core.database import AsyncSessionLocal, dispose_engine
from app.stores.expiry import sweep


async def domain_expiry() -> dict[str, int] | bool:
    async with AsyncSessionLocal() as session:
        done = await sweep(session)
    return False if done["failed"] else done


async def _once():
    try:
        return await domain_expiry()
    finally:
        await dispose_engine()


if __name__ == "__main__":
    print(asyncio.run(_once()))
