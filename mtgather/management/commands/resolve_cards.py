import json
import time
import urllib.request

from django.core.management.base import BaseCommand

from mtgather.models import Card


class Command(BaseCommand):
    help = "Resolve missing card names and images through Scryfall"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=250)

    def handle(self, *args, **options):
        done = 0
        pending = (
            Card.objects.filter(name="")
            | Card.objects.filter(image_url="")
            | Card.objects.filter(image_url__contains="/normal/")
        )
        for card in pending.distinct()[: options["limit"]]:
            try:
                request = urllib.request.Request(
                    "https://api.scryfall.com/cards/arena/%s" % card.arena_id,
                    headers={"User-Agent": "mtgather/0.1", "Accept": "application/json"},
                )
                with urllib.request.urlopen(request, timeout=10) as response:
                    data = json.load(response)
            except Exception:
                continue
            card.name = data.get("name", "")[:120]
            card.rarity = data.get("rarity", "")[:12]
            card.mana_cost = data.get("mana_cost", "")[:32]
            card.type_line = data.get("type_line", "")[:120]
            card.colors = "".join(data.get("colors") or [])[:8]
            images = data.get("image_uris") or {}
            if not images and data.get("card_faces"):
                images = (data["card_faces"][0] or {}).get("image_uris") or {}
            card.image_url = (
                images.get("large") or images.get("normal") or images.get("small") or ""
            )[:400]
            card.save()
            done += 1
            time.sleep(0.08)
        self.stdout.write("cards resolved: %d" % done)
