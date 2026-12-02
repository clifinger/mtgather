import threading
import time

from django import template
from django.utils.translation import get_language

from mtgather.models import Card

register = template.Library()

_cache: dict[str, tuple[float, dict[int, str]]] = {}
_lock = threading.Lock()
TTL = 600


def names_for(language: str) -> dict[int, str]:
    now = time.time()
    entry = _cache.get(language)
    if entry and now - entry[0] < TTL:
        return entry[1]

    from mtgather.models import CardName

    mapping = dict(CardName.objects.filter(lang=language).values_list("card_id", "name"))
    with _lock:
        _cache[language] = (now, mapping)
    return mapping


@register.simple_tag
def card_name(card: Card | None, fallback: str = "") -> str:
    if card is None:
        return fallback
    language = (get_language() or "en")[:2]
    if language != "en":
        translated = names_for(language).get(card.id)
        if translated:
            return translated
    return card.name or fallback or "#%s" % card.arena_id
