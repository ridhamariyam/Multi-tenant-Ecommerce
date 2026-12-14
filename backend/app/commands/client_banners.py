"""Seed a client store's homepage banners (hero slides) into its CMS.

The pictures live in app/commands/client_media/<store slug>/ (supplied by the
client for their own store). Each becomes a hero slide with a "Shop Now"
button to /products. The owner can change or remove them afterwards in the
admin (Content → Homepage banners).

Idempotent: a store that already has homepage banners is left alone, unless
--replace is given (which overwrites its banner list with these pictures).

    docker exec tws_ec2_api python -m app.commands.client_banners camaleonpayyans
    python -m app.commands.client_banners camaleonpayyans --replace

The storefront shows the same pictures (storefront-frontend/src/lib/
storefront/clientBanners.ts) while a store has no banners in its CMS.
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from sqlalchemy import select

from app.catalogue.uploads import store_image
from app.cms.constants import SectionType
from app.cms.models import HomeSection
from app.core.database import AsyncSessionLocal, dispose_engine
from app.tenants.models import Tenant

MEDIA = Path(__file__).with_name("client_media")

# store slug -> [(file, alt text)], in slide order.
BANNERS: dict[str, list[tuple[str, str]]] = {
    "camaleonpayyans": [
        ("banner-1.jpg", "Navy and white check shirt with stone chinos"),
        ("banner-2.jpg", "Navy buffalo check shirt with beige trousers"),
        ("banner-3.jpg", "Olive plaid flannel shirt, folded on a basketball"),
    ],
}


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
            url = await store_image(tid, "image/jpeg", (MEDIA / slug / name).read_bytes())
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
