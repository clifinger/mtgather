import gzip

import pytest

from mtgather.models import Card, Deck, Match, MatchEvent


@pytest.fixture
def sample_log(tmp_path):
    source = "tests/fixtures/one_match.log.gz"
    target = tmp_path / "Player.log"
    with gzip.open(source, "rt", encoding="utf-8") as handle:
        target.write_text(handle.read(), encoding="utf-8")
    return target


@pytest.fixture(autouse=True)
def archive_dir(tmp_path, monkeypatch):
    path = tmp_path / "logs"
    path.mkdir(exist_ok=True)
    monkeypatch.setenv("MTGATHER_ARCHIVE", str(path))
    monkeypatch.setenv("MTGATHER_DATA", str(tmp_path))
    return path


@pytest.fixture
def card(db):
    return Card.objects.create(arena_id=1, name="Lightning Strike", image_url="https://example.test/a.png")


@pytest.fixture
def deck(db):
    return Deck.objects.create(name="Red Mono", colors="R")


@pytest.fixture
def match(db, deck):
    return Match.objects.create(
        match_id="11111111-1111-1111-1111-111111111111",
        result=Match.WIN,
        turns=7,
        life_for=12,
        life_against=0,
        deck=deck,
    )


@pytest.fixture
def event(db, match, card):
    return MatchEvent.objects.create(
        match=match, turn=3, order=1, seat=1, mine=True, kind=MatchEvent.CREATURE, card=card
    )
