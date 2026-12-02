import os

import pytest
from django.core.management import call_command

from mtgather.management.commands.watch_log import archive_log
from mtgather.models import Match, MatchEvent


@pytest.mark.django_db(transaction=True)
def test_import_creates_a_single_match_with_events(sample_log):
    call_command("import_log", log=str(sample_log), rebuild=True, verbosity=0)

    assert Match.objects.count() == 1
    match = Match.objects.get()
    assert match.result in (Match.WIN, Match.LOSS)
    assert match.turns >= 1
    assert MatchEvent.objects.filter(match=match).count() > 0


@pytest.mark.django_db(transaction=True)
def test_import_is_idempotent(sample_log):
    call_command("import_log", log=str(sample_log), rebuild=True, verbosity=0)
    first = MatchEvent.objects.count()
    call_command("import_log", log=str(sample_log), rebuild=True, verbosity=0)
    assert Match.objects.count() == 1
    assert MatchEvent.objects.count() == first


def test_archive_log_copies_the_file(sample_log, archive_dir):
    saved = archive_log(str(sample_log))
    assert saved is not None
    assert os.path.exists(saved)
    assert list(archive_dir.glob("*.log"))


def test_archive_log_reuses_an_identical_copy(sample_log, archive_dir):
    first = archive_log(str(sample_log))
    second = archive_log(str(sample_log))
    assert first == second


@pytest.mark.django_db(transaction=True)
def test_import_without_match_writes_nothing(tmp_path):
    empty = tmp_path / "empty.log"
    empty.write_text("DETAILED LOGS: ENABLED\n", encoding="utf-8")
    call_command("import_log", log=str(empty), rebuild=True, verbosity=0)
    assert Match.objects.count() == 0
