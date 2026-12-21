"""Client stores: one folder per client, code shared by all of them in shared/.

    app/clients/
        __init__.py          this registry: store slug -> the client's Client entry
        shared/              common to every client store
            types.py         Client
            banners.py       seeds homepage banners: python -m app.clients.shared.banners
        <client_name>/       one client (e.g. camaleon_payyans/): everything theirs
            __init__.py      their Client entry (banner list)
            media/           their pictures
            data_*/          one-off production data scripts for their store

Python names can't have hyphens, so a client is camaleon_payyans here and
camaleon-payyans in the storefront and dashboard. To add a client, see
docs/adding-a-client.md.
"""

from app.clients.camaleon_payyans import CLIENT as CAMALEON_PAYYANS
from app.clients.shared.types import Client

__all__ = ["CLIENTS", "Client"]

# store slug -> client
CLIENTS: dict[str, Client] = {c.slug: c for c in (CAMALEON_PAYYANS,)}
