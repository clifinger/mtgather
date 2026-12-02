import hashlib
import os
import shutil
import time

from django.core.management import call_command
from django.core.management.base import BaseCommand

ARCHIVE_DIR = os.environ.get("MTGATHER_ARCHIVE") or os.path.expanduser(
    "~/.local/share/mtgather/logs"
)

LOG_CANDIDATES = [
    os.environ.get("MTGATHER_LOG", ""),
    "~/.local/share/mtga-standalone/pfx/drive_c/users/julien/AppData/LocalLow/"
    "Wizards Of The Coast/MTGA/Player.log",
]


class Command(BaseCommand):
    help = "Surveille Player.log et importe des qu'il change"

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
            self.stderr.write("aucun log trouve")
            return

        path = os.path.expanduser(path)
        self.stdout.write("surveillance: %s" % path)

        def signature():
            try:
                stat = os.stat(path)
            except OSError:
                return None
            return (stat.st_mtime, stat.st_size)

        os.makedirs(ARCHIVE_DIR, exist_ok=True)

        def archive():
            try:
                digest = hashlib.md5(open(path, "rb").read()).hexdigest()[:12]
            except OSError:
                return None
            target = os.path.join(ARCHIVE_DIR, "Player-%s-%s.log" % (time.strftime("%Y%m%d-%H%M%S"), digest))
            if os.path.exists(target):
                return target
            try:
                shutil.copy2(path, target)
            except OSError:
                return None
            return target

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
                saved = archive()
                if saved:
                    self.stdout.write("archive: %s" % os.path.basename(saved))
                try:
                    call_command("import_log", log=path, team=options["team"], verbosity=0)
                    call_command("resolve_cards", limit=40, verbosity=0)
                    call_command("sync_account", log=path, verbosity=0)
                    call_command("sync_decks", log=path, verbosity=0)
                    self.stdout.write("import: %s" % time.strftime("%H:%M:%S"))
                except Exception as exc:
                    self.stderr.write("echec import: %s" % exc)
                if options["once"]:
                    return
            time.sleep(options["poll"])
