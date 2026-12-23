"""Send one approved template to the team's own phone, to check the MSG91 set-up before switching on.

    python -m app.commands.whatsapp_test +919847012345
"""

from __future__ import annotations

import asyncio
import sys

from app.whatsapp import provider
from app.whatsapp.templates import ORDER_CONFIRMED, TEMPLATES


async def main(phone: str) -> None:
    if not provider.ready():
        sys.exit("Set WHATSAPP_PROVIDER, MSG91_AUTH_KEY and MSG91_WHATSAPP_NUMBER first.")
    try:
        print("MSG91 accepted it. Request id:", await provider.send(ORDER_CONFIRMED, phone, list(TEMPLATES[ORDER_CONFIRMED].samples), "test"))
    except (provider.NotSent, provider.Unknown) as exc:
        sys.exit(f"Not sent: {exc}")


if __name__ == "__main__":
    if len(sys.argv) != 2 or not sys.argv[1].startswith("+"):
        sys.exit(__doc__)
    asyncio.run(main(sys.argv[1]))
