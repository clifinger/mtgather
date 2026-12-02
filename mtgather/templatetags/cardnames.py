from django import template
from django.utils.translation import get_language

register = template.Library()


@register.simple_tag
def card_name(card, fallback=""):
    if card is None:
        return fallback
    language = (get_language() or "en")[:2]
    if language == "fr" and card.name_fr:
        return card.name_fr
    if language == "es" and card.name_es:
        return card.name_es
    return card.name or fallback or "#%s" % card.arena_id
