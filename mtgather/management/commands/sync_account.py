import json
import os
import re

from django.core.management.base import BaseCommand

from mtgather.models import Card, InventorySnapshot, OwnedCard

LOG_CANDIDATES = [
    os.environ.get("MTGATHER_LOG", ""),
    "~/.local/share/mtga-standalone/pfx/drive_c/users/julien/AppData/LocalLow/"
    "Wizards Of The Coast/MTGA/Player.log",
]


def json_blocks(raw, keyword):
    for match in re.finditer(re.escape(keyword), raw):
        start = raw.rfind("{", 0, match.start())
        if start == -1:
            continue
        depth = 0
        for index in range(start, len(raw)):
            char = raw[index]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    try:
                        yield json.loads(raw[start : index + 1])
                    except ValueError:
                        pass
                    break


class Command(BaseCommand):
    help = "Importe l'inventaire, la collection et les decks depuis les ecrans du jeu"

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
            self.stderr.write("aucun log trouve")
            return

        raw = open(os.path.expanduser(path), encoding="utf-8", errors="replace").read()

        inventory = None
        for data in json_blocks(raw, '"InventoryInfo"'):
            info = data.get("InventoryInfo")
            if isinstance(info, dict):
                inventory = info

        if inventory:
            last = InventorySnapshot.objects.first()
            identique = last and all(
                getattr(last, champ) == (inventory.get(cle) or 0)
                for champ, cle in (
                    ("gold", "Gold"),
                    ("gems", "Gems"),
                    ("vault", "TotalVaultProgress"),
                    ("wc_common", "WildCardCommons"),
                    ("wc_uncommon", "WildCardUnCommons"),
                    ("wc_rare", "WildCardRares"),
                    ("wc_mythic", "WildCardMythics"),
                    ("wc_track", "WcTrackPosition"),
                )
            )
        else:
            identique = True

        if inventory and not identique:
            snapshot = InventorySnapshot.objects.create(
                gold=inventory.get("Gold") or 0,
                gems=inventory.get("Gems") or 0,
                vault=inventory.get("TotalVaultProgress") or 0,
                wc_common=inventory.get("WildCardCommons") or 0,
                wc_uncommon=inventory.get("WildCardUnCommons") or 0,
                wc_rare=inventory.get("WildCardRares") or 0,
                wc_mythic=inventory.get("WildCardMythics") or 0,
                wc_track=inventory.get("WcTrackPosition") or 0,
            )
            self.stdout.write(
                "inventaire: %s or, %s gemmes, coffre %s%%, wildcards %s/%s/%s/%s"
                % (
                    snapshot.gold,
                    snapshot.gems,
                    snapshot.vault,
                    snapshot.wc_common,
                    snapshot.wc_uncommon,
                    snapshot.wc_rare,
                    snapshot.wc_mythic,
                )
            )

        cards = {}
        for data in json_blocks(raw, '"PlayerCards"'):
            payload = data.get("PlayerCards")
            if isinstance(payload, dict):
                for grp, count in payload.items():
                    if str(grp).isdigit():
                        cards[int(grp)] = int(count)
        stored = 0
        for grp, count in cards.items():
            card, _ = Card.objects.get_or_create(arena_id=grp)
            OwnedCard.objects.update_or_create(card=card, foil=False, defaults={"count": count})
            stored += 1
        self.stdout.write("collection: %d cartes" % stored)

        decks = []
        for data in json_blocks(raw, '"DeckGetDeckLists"'):
            for deck in data.get("Decks") or []:
                name = (deck.get("Name") or {}).get("locKey") or deck.get("Name")
                if isinstance(deck.get("Name"), str):
                    name = deck["Name"]
                main = deck.get("MainDeck") or []
                decks.append((name, len(main)))
        for name, size in decks:
            self.stdout.write("deck: %s (%d references)" % (name, size))
        if not decks:
            self.stdout.write("deck: aucune liste (ouvre l'ecran Decks dans le jeu)")
