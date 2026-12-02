import json
import time
import urllib.parse
import urllib.request

from django.core.management.base import BaseCommand

from mtgather.models import Card, Deck, MatchCard

FIELDS = {"fr": "name_fr", "es": "name_es"}
USER_AGENT = "mtgather/1.0"


def scryfall(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    return json.load(urllib.request.urlopen(request, timeout=25))


class Command(BaseCommand):
    help = "Fill localized card names (fr, es) from Scryfall printed names"

    def add_arguments(self, parser):
        parser.add_argument("--lang", default="fr")
        parser.add_argument("--limit", type=int, default=200)
        parser.add_argument("--all", action="store_true")
        parser.add_argument("--delay", type=float, default=0.12)

    def handle(self, *args, **options):
        language = options["lang"]
        if language not in FIELDS:
            self.stderr.write("unsupported language: %s" % language)
            return
        field = FIELDS[language]

        queryset = Card.objects.exclude(name="")
        if not options["all"]:
            used = set(
                MatchCard.objects.values_list("card_id", flat=True)
            ) | set(Deck.objects.values_list("cards__card_id", flat=True))
            queryset = queryset.filter(id__in=used)

        queryset = queryset.filter(**{field: ""})[: options["limit"]]
        pending = list(queryset)
        self.stdout.write("cards to localize: %d" % len(pending))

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
