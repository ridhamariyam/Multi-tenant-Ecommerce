"""Record sign-up payments that Razorpay captured but neither the browser nor the webhook reported.

    python -m app.commands.reconcile_billing   # one pass (the scheduler runs it every 10 minutes)

Asks Razorpay about the sign-up orders of the last 30 days that are still open
(or were replaced by another plan choice, since Razorpay keeps them payable),
and records any captured payment through the same service as the browser and
the webhook. A payment for a sign-up already paid is kept as a duplicate for
the team to refund. Automatic payments (Razorpay subscriptions) are checked the
same way: see app/subscriptions/autopay.py. Does nothing without Razorpay keys.
"""

from __future__ import annotations

import asyncio

from app.core.database import AsyncSessionLocal, dispose_engine


async def reconcile_billing() -> dict[str, int]:
    from app.charges import service as charges
    from app.payments import razorpay
    from app.subscriptions import autopay, setup_fee

    if razorpay.env_credentials() is None:
        return {"checked": 0}
    async with AsyncSessionLocal() as session:
        signups = await setup_fee.reconcile(session)
    async with AsyncSessionLocal() as session:
        automatic = await autopay.reconcile(session)
    async with AsyncSessionLocal() as session:
        charged = await charges.reconcile(session)
    return {**signups, **{f"autopay_{k}": v for k, v in automatic.items()}, **{f"charges_{k}": v for k, v in charged.items()}}


async def _once() -> dict[str, int]:
    try:
        return await reconcile_billing()
    finally:
        await dispose_engine()


def main() -> None:
    print(asyncio.run(_once()))


if __name__ == "__main__":
    main()
