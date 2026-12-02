import glob
import json
import os

from django.core.management import call_command
from django.core.management.base import BaseCommand

from mtgather.models import Deck, Match

LOG_CANDIDATES = [
    os.environ.get("MTGATHER_LOG", ""),
    "~/.local/share/mtga-standalone/pfx/drive_c/users/julien/AppData/LocalLow/"
    "Wizards Of The Coast/MTGA/Player.log",
    "~/.local/share/Steam/steamapps/compatdata/2141910/pfx/drive_c/users/steamuser/"
    "AppData/LocalLow/Wizards Of The Coast/MTGA/Player.log",
]


class Command(BaseCommand):
    help = "Full rebuild: every log, every match, every card"

    def add_arguments(self, parser):
        parser.add_argument("--log", default=None)
        parser.add_argument("--keep", action="store_true")

    def handle(self, *args, **options):
        archive = os.environ.get("MTGATHER_ARCHIVE") or os.path.expanduser(
            "~/.local/share/mtgather/logs"
        )

        logs = []
        if options["log"]:
            logs.append(os.path.expanduser(options["log"]))
        for candidate in LOG_CANDIDATES:
            if candidate:
                path = os.path.expanduser(candidate)
                if os.path.exists(path) and path not in logs:
                    logs.append(path)
        for path in sorted(glob.glob(os.path.join(archive, "*.log"))):
            if path not in logs:
                logs.append(path)

        logs = [path for path in logs if os.path.exists(path)]
        self.stdout.write("logs found: %d" % len(logs))

        for path in logs:
            try:
                call_command("import_log", log=path, rebuild=True, verbosity=0)
                self.stdout.write("imported: %s" % os.path.basename(path))
            except Exception as exc:
                self.stderr.write("skipped %s: %s" % (os.path.basename(path), exc))

        data_dir = os.environ.get("MTGATHER_DATA") or os.path.expanduser(
            "~/.local/share/mtgather"
        )
        marker = os.path.join(data_dir, "decks.sha")
        if os.path.exists(marker):
            os.remove(marker)

        call_command("resolve_cards", limit=5000, verbosity=0)
        call_command("sync_account", verbosity=0)
        call_command("sync_decks", verbosity=0)

        self.stdout.write(
            "rebuild done: %d matches, %d decks" % (Match.objects.count(), Deck.objects.count())
        )
