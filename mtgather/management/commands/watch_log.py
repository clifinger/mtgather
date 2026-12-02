import hashlib
import json
import os
import shutil
import time

from django.core.management import call_command
from django.core.management.base import BaseCommand


def archive_dir() -> str:
    configured = os.environ.get("MTGATHER_ARCHIVE")
    if configured:
        return configured
    return os.path.expanduser("~/.local/share/mtgather/logs")


def archive_log(path: str, target_dir: str | None = None) -> str | None:
    directory = target_dir or archive_dir()
    os.makedirs(directory, exist_ok=True)
    try:
        with open(path, "rb") as handle:
            digest = hashlib.md5(handle.read()).hexdigest()[:12]
    except OSError:
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = os.path.join(directory, "Player-%s-%s.log" % (stamp, digest))
    if os.path.exists(target):
        return target
    try:
        shutil.copy2(path, target)
    except OSError:
        return None
    return target

LOG_CANDIDATES = [
    os.environ.get("MTGATHER_LOG", ""),
    "~/.local/share/mtga-standalone/pfx/drive_c/users/julien/AppData/LocalLow/"
    "Wizards Of The Coast/MTGA/Player.log",
]


class Command(BaseCommand):
    help = "Watch Player.log and import whenever it changes"

    def add_arguments(self, parser):
        parser.add_argument("--log", default=None)
        parser.add_argument("--poll", type=float, default=2.0)
        parser.add_argument("--settle", type=float, default=3.0)
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--team", type=int, default=None)

    def handle(self, *args, **options):
        path = options["log"]
        if path is None:
            for candidate in LOG_CANDIDATES:
                candidate = os.path.expanduser(candidate)
                if os.path.exists(candidate):
                    path = candidate
                    break
        if not path:
            self.stderr.write("no log found")
            return

        path = os.path.expanduser(path)
        self.stdout.write("watching: %s" % path)

        def signature():
            try:
                stat = os.stat(path)
            except OSError:
                return None
            return (stat.st_mtime, stat.st_size)

        os.makedirs(archive_dir(), exist_ok=True)

        state_file = os.path.join(archive_dir(), "..", "state.json")
        state = {}
        try:
            state = json.load(open(state_file, encoding="utf-8"))
        except Exception:
            state = {}

        from mtgather.models import Match

        previous = state.get("log")
        changed_log = bool(previous) and previous != path
        empty_db = not Match.objects.exists()
        if changed_log or empty_db:
            self.stdout.write(
                "full rebuild (log changed: %s, empty db: %s)" % (changed_log, empty_db)
            )
            call_command("rebuild", log=path, verbosity=0)
        os.makedirs(os.path.dirname(state_file), exist_ok=True)
        json.dump({"log": path}, open(state_file, "w", encoding="utf-8"))

        last = None
        while True:
            current = signature()
            if current and current != last:
                time.sleep(options["settle"])
                if signature() != current:
                    last = signature()
                    if options["once"]:
                        return
                    time.sleep(options["poll"])
                    continue
                last = current
                saved = archive_log(path)
                if saved:
                    self.stdout.write("archive: %s" % os.path.basename(saved))
                try:
                    call_command("import_log", log=path, team=options["team"], verbosity=0)
                    call_command("resolve_cards", limit=40, verbosity=0)
                    call_command("sync_account", log=path, verbosity=0)
                    call_command("sync_decks", log=path, verbosity=0)
                    self.stdout.write("import: %s" % time.strftime("%H:%M:%S"))
                except Exception as exc:
                    self.stderr.write("import failed: %s" % exc)
                if options["once"]:
                    return
            time.sleep(options["poll"])
