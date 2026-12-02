import gzip
import json
import os
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from django.core.management.base import BaseCommand
from django.db import transaction

from mtgather.models import Card, CardName

LANGUAGES = {
    "fr": "French",
    "es": "Spanish",
    "de": "German",
    "it": "Italian",
    "pt": "Portuguese",
    "ja": "Japanese",
    "ko": "Korean",
    "ru": "Russian",
    "zhs": "Chinese Simplified",
    "zht": "Chinese Traditional",
}
USER_AGENT = "mtgather/1.0"


def scryfall(url: str) -> dict:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    return json.load(urllib.request.urlopen(request, timeout=120))


def card_image(row: dict) -> str:
    uris = row.get("image_uris") or {}
    if not uris:
        faces = row.get("card_faces") or []
        for face in faces:
            uris = face.get("image_uris") or {}
            if uris:
                break
    return uris.get("large") or uris.get("normal") or ""


def read_bulk_names(path: str) -> dict[str, dict[str, dict[str, str]]]:
    collected: dict[str, dict[str, dict[str, str]]] = {}
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            printed = row.get("printed_name")
            language = row.get("lang")
            if not printed or language not in LANGUAGES:
                continue
            name = row.get("name", "")
            if name:
                collected.setdefault(name, {})[language] = {
                    "name": printed[:120],
                    "image": card_image(row),
                }
    return collected


class Command(BaseCommand):
    help = "Fill localized card names for every Scryfall language, from the bulk file or the API"

    quiet = False
    refresh_days = 7.0

    def add_arguments(self, parser):
        parser.add_argument("--lang", default="fr")
        parser.add_argument("--limit", type=int, default=200)
        parser.add_argument("--all", action="store_true")
        parser.add_argument("--bulk", action="store_true")
        parser.add_argument("--bulk-type", default="all_cards")
        parser.add_argument("--keep", default=None)
        parser.add_argument("--workers", type=int, default=1)
        parser.add_argument("--delay", type=float, default=0.12)
        parser.add_argument("--quiet", action="store_true")
        parser.add_argument("--refresh-days", type=float, default=7)

    def say(self, message: str) -> None:
        if not self.quiet:
            self.stdout.write(message)

    def handle(self, *args, **options):
        self.quiet = options["quiet"]
        self.refresh_days = options["refresh_days"]
        if options["bulk"]:
            self.bulk(options["bulk_type"], options["keep"])
            return
        self.one_by_one(options)

    def download(self, bulk_type: str, keep: str | None) -> str:
        meta = scryfall("https://api.scryfall.com/bulk-data")
        entry = next(row for row in meta["data"] if row["type"] == bulk_type)
        self.say("bulk: %s" % entry["jsonl_download_uri"])
        path = keep or os.path.join(tempfile.gettempdir(), "scryfall-%s.jsonl.gz" % bulk_type)
        age_days = (time.time() - os.path.getmtime(path)) / 86400 if os.path.exists(path) else 999
        fresh = os.path.exists(path) and os.path.getsize(path) > 1000 and age_days < self.refresh_days
        if not fresh:
            urllib.request.urlretrieve(entry["jsonl_download_uri"], path)
        self.say("downloaded: %.1f MB" % (os.path.getsize(path) / 1e6))
        return path

    def bulk(self, bulk_type: str, keep: str | None) -> None:
        path = self.download(bulk_type, keep)
        collected = read_bulk_names(path)
        self.say(
            "names collected: %d english names, %d languages"
            % (len(collected), len(LANGUAGES))
        )

        cards = list(Card.objects.exclude(name="").filter(name__in=collected).only("id", "name"))
        self.say("cards matched: %d" % len(cards))

        rows = []
        for card in cards:
            for language, entry in collected.get(card.name, {}).items():
                rows.append(
                    CardName(
                        card_id=card.id,
                        lang=language,
                        name=entry["name"],
                        image_url=entry["image"],
                    )
                )

        with transaction.atomic():
            CardName.objects.all().delete()
            for start in range(0, len(rows), 4000):
                CardName.objects.bulk_create(rows[start : start + 4000], ignore_conflicts=True)

        for language in LANGUAGES:
            count = CardName.objects.filter(lang=language).count()
            if count:
                self.say("  %-3s %5d" % (language, count))

    def one_by_one(self, options) -> None:
        language = options["lang"]
        if language not in LANGUAGES:
            self.stderr.write("unsupported language: %s" % language)
            return

        available = CardName.objects.filter(lang=language).values_list("card_id", flat=True)
        queryset = (
            Card.objects.exclude(name="")
            .exclude(name__endswith=" token")
            .exclude(name__startswith="#")
            .exclude(id__in=available)
            .order_by("id")
        )

        pending = list(queryset[: options["limit"]])
        self.say("cards to localize: %d" % len(pending))

        if options["workers"] > 1:
            self.parallel(pending, language, options["workers"])
            return

        done = 0
        for card in pending:
            printed = self.lookup(card.name, language)
            if printed:
                CardName.objects.update_or_create(
                    card_id=card.id, lang=language, defaults={"name": printed[:120]}
                )
                done += 1
            time.sleep(options["delay"])

        self.say("localized: %d" % done)

    def parallel(self, pending, language: str, workers: int) -> None:
        from concurrent.futures import ThreadPoolExecutor

        from django.db import connections

        def resolve(card: Card) -> int:
            printed = self.lookup(card.name, language, retries=3)
            if not printed:
                return 0
            CardName.objects.update_or_create(
                card_id=card.id, lang=language, defaults={"name": printed[:120]}
            )
            connections.close_all()
            return 1

        done = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for result in pool.map(resolve, pending):
                done += result

        self.say("localized: %d" % done)

    @staticmethod
    def lookup(name: str, language: str, retries: int = 1) -> str | None:
        query = urllib.parse.quote('!"%s" lang:%s' % (name, language))
        for attempt in range(retries):
            try:
                data = scryfall("https://api.scryfall.com/cards/search?q=" + query)
            except urllib.error.HTTPError as exc:
                if exc.code == 429:
                    time.sleep(2 * (attempt + 1))
                    continue
                return None
            except Exception:
                time.sleep(0.5)
                continue
            return next(
                (row.get("printed_name") for row in data.get("data") or [] if row.get("printed_name")),
                None,
            )
        return None
