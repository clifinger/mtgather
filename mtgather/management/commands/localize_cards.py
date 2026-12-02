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

from mtgather.models import Card, Deck, MatchCard

FIELDS = {"fr": "name_fr", "es": "name_es"}
USER_AGENT = "mtgather/1.0"


def scryfall(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    return json.load(urllib.request.urlopen(request, timeout=60))


class Command(BaseCommand):
    help = "Fill localized card names (fr, es) from the Scryfall bulk file or the search API"

    def add_arguments(self, parser):
        parser.add_argument("--lang", default="fr")
        parser.add_argument("--limit", type=int, default=200)
        parser.add_argument("--all", action="store_true")
        parser.add_argument("--bulk", action="store_true")
        parser.add_argument("--keep", default=None)
        parser.add_argument("--delay", type=float, default=0.12)
        parser.add_argument("--workers", type=int, default=1)

    def handle(self, *args, **options):
        if options["bulk"]:
            self.bulk(options["keep"])
            return
        self.one_by_one(options)

    def bulk(self, keep):
        meta = scryfall("https://api.scryfall.com/bulk-data")
        entry = next(row for row in meta["data"] if row["type"] == "default_cards")
        url = entry["jsonl_download_uri"]
        self.stdout.write("bulk: %s" % url)

        path = keep or os.path.join(tempfile.gettempdir(), "scryfall-default-cards.jsonl.gz")
        if not os.path.exists(path):
            urllib.request.urlretrieve(url, path)
        self.stdout.write("downloaded: %.1f MB" % (os.path.getsize(path) / 1e6))

        names = {}
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                printed = row.get("printed_name")
                language = row.get("lang")
                if not printed or language not in FIELDS:
                    continue
                names.setdefault(row.get("name", ""), {})[language] = printed[:120]

        self.stdout.write("printed names collected: %d" % len(names))

        pending = list(Card.objects.exclude(name="").filter(name__in=names))
        self.stdout.write("cards matched: %d" % len(pending))

        with transaction.atomic():
            for card in pending:
                entry = names.get(card.name) or {}
                changed = []
                if entry.get("fr") and card.name_fr != entry["fr"]:
                    card.name_fr = entry["fr"]
                    changed.append("name_fr")
                if entry.get("es") and card.name_es != entry["es"]:
                    card.name_es = entry["es"]
                    changed.append("name_es")
                if changed:
                    card.save(update_fields=changed)

        self.stdout.write(
            "fr: %d | es: %d"
            % (
                Card.objects.exclude(name_fr="").count(),
                Card.objects.exclude(name_es="").count(),
            )
        )

    def one_by_one(self, options):
        language = options["lang"]
        if language not in FIELDS:
            self.stderr.write("unsupported language: %s" % language)
            return
        field = FIELDS[language]

        queryset = (
            Card.objects.exclude(name="")
            .exclude(name__endswith=" token")
            .exclude(name__startswith="#")
            .order_by("id")
        )
        if not options["all"]:
            used = set(MatchCard.objects.values_list("card_id", flat=True)) | set(
                Deck.objects.values_list("cards__card_id", flat=True)
            )
            queryset = queryset.filter(id__in=used)

        pending = list(queryset.filter(**{field: ""})[: options["limit"]])
        self.stdout.write("cards to localize: %d" % len(pending))

        if options["workers"] > 1:
            self.parallel(pending, field, language, options["workers"])
            return

        done = 0
        for card in pending:
            query = urllib.parse.quote('!"%s" lang:%s' % (card.name, language))
            try:
                data = scryfall("https://api.scryfall.com/cards/search?q=" + query)
            except Exception:
                time.sleep(0.6)
                continue
            printed = next(
                (row.get("printed_name") for row in data.get("data") or [] if row.get("printed_name")),
                None,
            )
            if printed:
                setattr(card, field, printed[:120])
                card.save(update_fields=[field])
                done += 1
            time.sleep(options["delay"])

        self.stdout.write("localized: %d" % done)

    def parallel(self, pending, field, language, workers):
        from concurrent.futures import ThreadPoolExecutor
        from django.db import connections

        def resolve(card):
            query = urllib.parse.quote('!"%s" lang:%s' % (card.name, language))
            data = None
            for attempt in range(4):
                try:
                    data = scryfall("https://api.scryfall.com/cards/search?q=" + query)
                    break
                except urllib.error.HTTPError as exc:
                    if exc.code == 429:
                        time.sleep(1.5 * (attempt + 1))
                        continue
                    return 0
                except Exception:
                    time.sleep(0.8)
                    continue
            if data is None:
                return 0
            printed = next(
                (row.get("printed_name") for row in data.get("data") or [] if row.get("printed_name")),
                None,
            )
            if not printed:
                return 0
            Card.objects.filter(id=card.id).update(**{field: printed[:120]})
            connections.close_all()
            return 1

        done = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for result in pool.map(resolve, pending):
                done += result

        self.stdout.write("localized: %d" % done)
