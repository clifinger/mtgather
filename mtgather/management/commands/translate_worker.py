import os
import time

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connection

INTERVAL = 6 * 3600


class Command(BaseCommand):
    help = "Background translator: fills every card name in every Scryfall language"

    def add_arguments(self, parser):
        parser.add_argument("--interval", type=int, default=INTERVAL)
        parser.add_argument("--once", action="store_true")

    def wait_for_database(self):
        while True:
            try:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='mtgather_cardname'"
                    )
                    if cursor.fetchone()[0]:
                        return
            except Exception:
                pass
            time.sleep(5)

    def pass_once(self):
        data_dir = os.environ.get("MTGATHER_DATA") or os.path.expanduser("~/.local/share/mtgather")
        keep = os.path.join(data_dir, "scryfall-all_cards.jsonl.gz")
        try:
            call_command("localize_cards", bulk=True, keep=keep, verbosity=0, quiet=True)
        except Exception as exc:
            self.stderr.write("bulk pass failed: %s" % exc)

    def handle(self, *args, **options):
        self.wait_for_database()
        self.stdout.write("translator: database ready")

        self.pass_once()
        if options["once"]:
            return

        while True:
            time.sleep(options["interval"])
            self.pass_once()
