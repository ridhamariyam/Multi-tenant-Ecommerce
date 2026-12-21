"""Seed a client store's homepage banners (hero slides) into its CMS.

The pictures live in the client's folder, app/clients/<client_name>/media/
(supplied by the client for their own store; the list is in its __init__.py).
Each becomes a hero slide with a "Shop Now" button to /products. The owner can
change or remove them afterwards in the admin (Content → Homepage banners).

Idempotent: a store that already has homepage banners is left alone, unless
--replace is given (which overwrites its banner list with these pictures).

    python -m app.clients.shared.banners camaleonpayyans
    python -m app.clients.shared.banners camaleonpayyans --replace

(python -m app.commands.client_banners ... still works: it forwards here.)
"""

from __future__ import annotations

import argparse
import asyncio

from sqlalchemy import select

from app.catalogue.uploads import store_image
from app.clients import CLIENTS
from app.cms.constants import SectionType
from app.cms.models import HomeSection
from app.core.database import AsyncSessionLocal, dispose_engine
from app.tenants.models import Tenant

# store slug -> [(file, alt text)], in slide order: clients that have banners.
BANNERS: dict[str, list[tuple[str, str]]] = {s: c.banners for s, c in CLIENTS.items() if c.banners}


async def seed(slug: str, *, replace: bool) -> None:
    pictures = BANNERS[slug]
    async with AsyncSessionLocal() as session:
        tenant = await session.scalar(select(Tenant).where(Tenant.slug == slug))
        if tenant is None:
            raise SystemExit(f"No store with slug {slug!r}.")
        tid = tenant.id

        section = await session.scalar(
            select(HomeSection).where(
                HomeSection.tenant_id == tid,
                HomeSection.section_type == SectionType.HERO_BANNER.value,
            )
        )
        if section is not None and section.items and not replace:
            print(f"{slug} already has {len(section.items)} homepage banner(s); left alone.")
            print("Run again with --replace to overwrite them.")
            return

        items = []
        for name, alt in pictures:
            url = await store_image(tid, "image/jpeg", (CLIENTS[slug].media / name).read_bytes())
            items.append({
                "image_url": url, "mobile_image_url": None, "video_url": None,
                "heading": None, "text": None, "alt_text": alt,
                "link_url": "/products", "cta_label": "Shop Now",
            })  # fmt: skip

        if section is None:
            session.add(HomeSection(
                tenant_id=tid, section_type=SectionType.HERO_BANNER.value,
                title="Homepage banners", is_active=True, position=0, items=items,
            ))  # fmt: skip
        else:
            section.items, section.is_active = items, True
        await session.commit()
        print(f"{slug}: {len(items)} homepage banners saved.")
    await dispose_engine()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("slug", choices=sorted(BANNERS), help="The client store's slug")
    parser.add_argument(
        "--replace", action="store_true", help="Overwrite banners the store already has"
    )
    args = parser.parse_args()
    asyncio.run(seed(args.slug, replace=args.replace))


if __name__ == "__main__":
    main()
