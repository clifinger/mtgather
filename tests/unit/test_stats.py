import pytest

from mtgather.models import Deck, Match
from mtgather.views import compute_stats


@pytest.fixture
def played(db):
    deck = Deck.objects.create(name="Red Mono", colors="R")
    rows = [
        ("aaaaaaaa-0000-0000-0000-000000000001", Match.WIN, 8, "2026-12-01T10:00:00Z"),
        ("aaaaaaaa-0000-0000-0000-000000000002", Match.WIN, 10, "2026-12-01T10:10:00Z"),
        ("aaaaaaaa-0000-0000-0000-000000000003", Match.LOSS, 12, "2026-12-01T10:20:00Z"),
    ]
    for match_id, result, turns, played_at in rows:
        Match.objects.create(
            match_id=match_id,
            result=result,
            turns=turns,
            life_for=20,
            life_against=0,
            deck=deck,
            played_at=played_at,
        )
    return Match.objects.all()


def test_win_rate_counts_wins_and_losses(played):
    stats = compute_stats(played)
    assert (stats.total, stats.wins, stats.losses) == (3, 2, 1)
    assert stats.win_rate == pytest.approx(66.7, abs=0.1)


def test_average_and_fastest_turns(played):
    stats = compute_stats(played)
    assert stats.avg_turns == pytest.approx(10.0)
    assert stats.fastest_win == 8


def test_streak_stops_at_the_first_break(played):
    stats = compute_stats(played)
    assert (stats.streak, stats.streak_kind) == (1, "loss")


def test_empty_queryset_has_zeroed_stats(db):
    stats = compute_stats(Match.objects.all())
    assert (stats.total, stats.wins, stats.win_rate, stats.fastest_win) == (0, 0, 0.0, None)
