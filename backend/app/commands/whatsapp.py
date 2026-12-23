"""WhatsApp messages: find what to say, then send it. And the owner's daily summary.

    python -m app.commands.whatsapp   # one pass (the scheduler runs it every 30 seconds)
"""

from __future__ import annotations

import asyncio

from app.core.database import AsyncSessionLocal, dispose_engine
from app.whatsapp import events, service, summary


async def whatsapp_messages() -> dict[str, int] | bool:
    async with AsyncSessionLocal() as session:
        found = await events.queue_all(session)
        sent = await service.send_due(session)
    return False if found["failed"] else {"queued": found["queued"], **sent}


async def daily_summaries() -> dict[str, int] | bool:
    async with AsyncSessionLocal() as session:
        done = await summary.send_all(session)
    return False if done["failed"] else done


async def invoice_numbers() -> int:
    from app.orders.invoices import number_dispatched

    async with AsyncSessionLocal() as session:
        return await number_dispatched(session)


async def _once():
    try:
        return await whatsapp_messages()
    finally:
        await dispose_engine()


if __name__ == "__main__":
    print(asyncio.run(_once()))
