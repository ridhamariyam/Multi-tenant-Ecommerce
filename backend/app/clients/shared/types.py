from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Client:
    """One client store's own backend files."""

    slug: str  # the store's slug (tenants.slug)
    folder: Path  # app/clients/<client_name>/
    # Homepage banners, in slide order: (file in folder/media, alt text).
    banners: list[tuple[str, str]] = field(default_factory=list)

    @property
    def media(self) -> Path:
        return self.folder / "media"
