import threading
import time

from django import template
from django.utils.translation import get_language

from mtgather.models import Card

register = template.Library()

_cache: dict[str, tuple[float, dict[int, tuple[str, str]]]] = {}
_lock = threading.Lock()
TTL = 600


def entries_for(language: str) -> dict[int, tuple[str, str]]:
    now = time.time()
    cached = _cache.get(language)
    if cached and now - cached[0] < TTL:
        return cached[1]

    from mtgather.models import CardName

    mapping = {
        card_id: (name, image)
        for card_id, name, image in CardName.objects.filter(lang=language).values_list(
            "card_id", "name", "image_url"
        )
    }
    with _lock:
        _cache[language] = (now, mapping)
    return mapping


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def language_code() -> str:
    return (get_language() or "en")[:2]


@register.simple_tag
def card_name(card: Card | None, fallback: str = "") -> str:
    if card is None:
        return fallback
    language = language_code()
    if language != "en":
        entry = entries_for(language).get(card.id)
        if entry and entry[0]:
            return entry[0]
    return card.name or fallback or "#%s" % card.arena_id


@register.simple_tag
def card_image(card: Card | None) -> str:
    if card is None:
        return ""
    language = language_code()
    if language != "en":
        entry = entries_for(language).get(card.id)
        if entry and entry[1]:
            return entry[1]
    return card.image_url or ""
