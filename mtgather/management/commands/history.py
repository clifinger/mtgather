import json

from django.core.management.base import BaseCommand

from mtgather.models import Card, Deck, DeckCard, InventorySnapshot, Match, MatchCard, MatchEvent


class Command(BaseCommand):
    help = "Export or import the whole history as JSON"

    def add_arguments(self, parser):
        parser.add_argument("action", choices=["export", "import"])
        parser.add_argument("path")

    def handle(self, *args, **options):
        if options["action"] == "export":
            payload = {
                "cards": list(Card.objects.values()),
                "decks": list(Deck.objects.values()),
                "deck_cards": list(DeckCard.objects.values()),
                "matches": list(Match.objects.values()),
                "match_cards": list(MatchCard.objects.values()),
                "match_events": list(MatchEvent.objects.values()),
                "inventory": list(InventorySnapshot.objects.values()),
            }
            with open(options["path"], "w", encoding="utf-8") as handle:
                json.dump(payload, handle, default=str)
            self.stdout.write(
                "exported: %d matches, %d events, %d cards"
                % (len(payload["matches"]), len(payload["match_events"]), len(payload["cards"]))
            )
            return

        with open(options["path"], encoding="utf-8") as handle:
            payload = json.load(handle)

        for row in payload.get("cards", []):
            Card.objects.update_or_create(arena_id=row["arena_id"], defaults=row)
        for row in payload.get("decks", []):
            Deck.objects.update_or_create(arena_id=row.get("arena_id") or row["name"], defaults=row)
        for row in payload.get("deck_cards", []):
            DeckCard.objects.get_or_create(
                deck_id=row["deck_id"], card_id=row["card_id"], defaults={"count": row["count"]}
            )
        for row in payload.get("matches", []):
            Match.objects.update_or_create(match_id=row["match_id"], defaults=row)
        for row in payload.get("match_cards", []):
            MatchCard.objects.get_or_create(
                match_id=row["match_id"],
                card_id=row["card_id"],
                defaults={"count": row["count"], "mine": row["mine"]},
            )
        for row in payload.get("match_events", []):
            MatchEvent.objects.get_or_create(
                match_id=row["match_id"],
                turn=row["turn"],
                order=row["order"],
                defaults=row,
            )
        for row in payload.get("inventory", []):
            InventorySnapshot.objects.get_or_create(
                taken_at=row["taken_at"],
                defaults={k: v for k, v in row.items() if k not in ("id", "taken_at")},
            )

        self.stdout.write("imported: %d matches" % Match.objects.count())
