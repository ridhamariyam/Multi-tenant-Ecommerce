"""Client folders: every registered client's files are where its entry says."""

import pytest

from app.clients import CLIENTS
from app.clients.shared import banners
from app.commands import client_banners


def test_camaleon_is_registered_under_its_store_slug():
    assert CLIENTS["camaleonpayyans"].folder.name == "camaleon_payyans"


@pytest.mark.parametrize("slug", sorted(CLIENTS))
def test_every_banner_file_exists_and_is_a_jpeg(slug):
    client = CLIENTS[slug]
    for name, alt in client.banners:
        data = (client.media / name).read_bytes()
        assert data[:3] == b"\xff\xd8\xff", name
        assert alt


def test_banner_command_offers_only_clients_with_banners():
    assert set(banners.BANNERS) == {s for s, c in CLIENTS.items() if c.banners}
    assert len(banners.BANNERS["camaleonpayyans"]) == 3


def test_old_command_name_still_runs_the_shared_command():
    assert client_banners.main is banners.main
