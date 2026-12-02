import hashlib
import json
import os
import re

from django.core.management.base import BaseCommand

from mtgather.models import Card, Deck, DeckCard, Match

LOG_CANDIDATES = [
    os.environ.get("MTGATHER_LOG", ""),
    "~/.local/share/mtga-standalone/pfx/drive_c/users/julien/AppData/LocalLow/"
    "Wizards Of The Coast/MTGA/Player.log",
]


def pretty(name):
    if not name:
        return ""
    if name.startswith("?=?"):
        name = name.rsplit("/", 1)[-1]
        return "Precon " + name.replace("_", " ")
    return name.strip()


def read_decks(raw):
    names = {}
    for match in re.finditer(
        r'"DeckIdInternal":\s*"([0-9a-f-]{36})"[^}]{0,200}?"Name":\s*"([^"]{0,60})"', raw
    ):
        names[match.group(1)] = match.group(2)

    start = raw.find('"DecksInternal"')
    if start < 0:
        return names, {}
    blob = raw[start : start + 800000]
    decks = {}
    for match in re.finditer(r'"([0-9a-f-]{36})":\s*\{\s*"MainDeck":\s*\[', blob):
        cursor = blob.index("[", match.end() - 1)
        depth = 0
        for index in range(cursor, len(blob)):
            char = blob[index]
            if char == "[":
                depth += 1
            elif char == "]":
                depth -= 1
                if depth == 0:
                    try:
                        decks[match.group(1)] = json.loads(blob[cursor : index + 1])
                    except ValueError:
                        pass
                    break
    return {deck_id: names.get(deck_id, "") for deck_id in decks}, decks


class Command(BaseCommand):
    help = "Read deck lists from the log and assign the played deck to matches"

    def add_arguments(self, parser):
        parser.add_argument("--log", default=None)

    def handle(self, *args, **options):
        path = options["log"]
        if not path:
            for candidate in LOG_CANDIDATES:
                candidate = os.path.expanduser(candidate)
                if os.path.exists(candidate):
                    path = candidate
                    break
        if not path or not os.path.exists(path):
            self.stderr.write("no log found")
            return

        raw = open(os.path.expanduser(path), encoding="utf-8", errors="replace").read()
        result = read_decks(raw)
        if not result:
            self.stderr.write("no deck list in the log (open the Decks screen in game)")
            return
        names, lists = result

        signature = hashlib.sha256(
            json.dumps(lists, sort_keys=True).encode("utf-8")
        ).hexdigest()
        data_dir = os.environ.get("MTGATHER_DATA") or os.path.expanduser(
            "~/.local/share/mtgather"
        )
        marker = os.path.join(data_dir, "decks.sha")
        previous = ""
        if os.path.exists(marker):
            previous = open(marker, encoding="utf-8").read().strip()

        if signature == previous:
            self.stdout.write("decks: unchanged")
        stored = 0
        for deck_id, cards in ([] if signature == previous else lists.items()):
            label = pretty(names.get(deck_id))
            if not label:
                continue
            deck, _ = Deck.objects.get_or_create(name=label)
            if deck.arena_id != deck_id:
                deck.arena_id = deck_id
                deck.save(update_fields=["arena_id"])
            deck.cards.all().delete()
            for entry in cards:
                card, _ = Card.objects.get_or_create(arena_id=entry.get("cardId"))
                DeckCard.objects.create(
                    deck=deck, card=card, count=entry.get("quantity") or 1
                )
            stored += 1
        if signature != previous:
            os.makedirs(os.path.dirname(marker), exist_ok=True)
            open(marker, "w", encoding="utf-8").write(signature)
        self.stdout.write("decks read: %d" % stored)

        for match in Match.objects.all():
            if match.deck_id:
                continue
            mine = {mc.card.arena_id for mc in match.cards.filter(mine=True)}
            if not mine:
                continue
            best = None
            for deck in Deck.objects.exclude(cards=None).distinct():
                ids = {dc.card.arena_id for dc in deck.cards.select_related("card")}
                if not ids:
                    continue
                common = len(mine & ids)
                if common >= 3 and common / len(mine) >= 0.6:
                    usage = Match.objects.filter(deck=deck).exclude(pk=match.pk).count()
                    score = (common / len(mine), common, usage)
                    if not best or score > best[0]:
                        best = (score, deck)
            if best:
                match.deck = best[1]
                match.save(update_fields=["deck"])
                self.stdout.write(
                    "match %s -> %s (%.0f%%)"
                    % (match.pk, best[1].name, best[0][0] * 100)
                )
