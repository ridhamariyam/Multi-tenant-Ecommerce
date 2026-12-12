"""Re-encrypt every stored brand secret under the current SECRETS_ENCRYPTION_KEY.

    python -m app.commands.rotate_secrets_key           # dry run: counts only, changes nothing
    python -m app.commands.rotate_secrets_key --apply   # re-encrypt, in one transaction

Run it after setting SECRETS_ENCRYPTION_KEY to the NEW key and
SECRETS_ENCRYPTION_KEY_PREVIOUS to the OLD key (the app reads with either, so
brands' payments and couriers keep working throughout). When it reports
`"done": true`, remove SECRETS_ENCRYPTION_KEY_PREVIOUS.

Covers payment_gateway_accounts (Razorpay key secret, webhook secret) and
courier_accounts (Shiprocket password, webhook token). Idempotent: values
already under the new key are counted and left alone. If any value opens with
neither key, it changes nothing and exits 1, naming the rows (never values).
Prints one JSON object.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from sqlalchemy import select

from app.core import secret_box

FIELDS = {
    "payment_gateway_accounts": ("key_secret_encrypted", "webhook_secret_encrypted"),
    "courier_accounts": ("api_password_encrypted", "webhook_token_encrypted"),
}


def _models():
    from app.payments.gateway import PaymentGatewayAccount
    from app.shipments.accounts import CourierAccount

    return {"payment_gateway_accounts": PaymentGatewayAccount, "courier_accounts": CourierAccount}


async def run(apply: bool) -> dict:
    from app.core.config import get_settings
    from app.core.database import AsyncSessionLocal, dispose_engine

    settings = get_settings()
    report: dict = {
        "apply": apply,
        "previous_key_set": bool(settings.secrets_encryption_key_previous),
        "already_current": 0,
        "reencrypted": 0,
        "unreadable": [],
    }
    try:
        async with AsyncSessionLocal() as session:
            for table, model in _models().items():
                rows = (await session.scalars(select(model).with_for_update())).all()
                for row in rows:
                    for field in FIELDS[table]:
                        token = getattr(row, field)
                        if not token:
                            continue
                        if secret_box.readable_with_current_key(token):
                            report["already_current"] += 1
                            continue
                        try:
                            setattr(row, field, secret_box.reencrypt(token))
                            report["reencrypted"] += 1
                        except secret_box.SecretUnreadable:
                            report["unreadable"].append(f"{table}.{field} tenant={row.tenant_id}")
            if report["unreadable"] or not apply:
                await session.rollback()
            else:
                await session.commit()
    finally:
        await dispose_engine()
    report["done"] = apply and not report["unreadable"]
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="write the re-encrypted values (default: dry run)")
    args = parser.parse_args(argv)
    report = asyncio.run(run(args.apply))
    print(json.dumps(report, indent=2))
    return 1 if report["unreadable"] else 0


if __name__ == "__main__":
    sys.exit(main())
