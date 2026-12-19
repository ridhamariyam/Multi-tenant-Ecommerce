"""Grant or revoke platform administration for a merchant account.

    python -m app.commands.platform_admin grant  someone@example.com
    python -m app.commands.platform_admin revoke someone@example.com
    python -m app.commands.platform_admin list
    python -m app.commands.platform_admin reset-two-step someone@example.com

reset-two-step turns two-step login off for an account whose phone is lost;
the person then signs in with the password and turns it on again.

There is deliberately no API for this: the first platform administrator has
to be made by someone with shell access to the deployment.
"""

from __future__ import annotations

import argparse
import asyncio

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, dispose_engine
from app.merchants.models import MerchantAccount


async def run(action: str, email: str | None) -> int:
    async with AsyncSessionLocal() as session:
        if action == "list":
            admins = await session.scalars(
                select(MerchantAccount)
                .where(MerchantAccount.is_platform_admin.is_(True))
                .order_by(MerchantAccount.email)
            )
            for account in admins:
                print(account.email)
            return 0

        account = await session.scalar(
            select(MerchantAccount).where(MerchantAccount.email == (email or "").strip().lower())
        )
        if account is None:
            print(f"No merchant account with email {email!r}")
            return 1
        if action == "reset-two-step":
            from app.subscriptions.audit import record_platform_event

            account.totp_secret, account.totp_enabled_at, account.totp_last_step = None, None, None
            await record_platform_event(
                session, "shell", "two_step.reset", "merchant_account", str(account.id),
                f"Two-step login reset from the server shell for {account.email}",
            )  # fmt: skip
            await session.commit()
            print(f"{account.email}: two-step login is off.")
            print("Sign in with the password, then turn it on again.")
            return 0
        account.is_platform_admin = action == "grant"
        await session.commit()
        print(f"{account.email}: platform admin {'granted' if action == 'grant' else 'revoked'}")
        return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("grant", "revoke", "list", "reset-two-step"))
    parser.add_argument("email", nargs="?")
    args = parser.parse_args()
    if args.action != "list" and not args.email:
        parser.error("an email is required")

    async def _main() -> int:
        try:
            return await run(args.action, args.email)
        finally:
            await dispose_engine()

    raise SystemExit(asyncio.run(_main()))


if __name__ == "__main__":
    main()
