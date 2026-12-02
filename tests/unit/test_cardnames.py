import pytest
from django.utils import translation

from mtgather.models import Card, CardName
from mtgather.templatetags.cardnames import card_name, names_for


@pytest.fixture
def strike(db):
    return Card.objects.create(arena_id=42, name="Lightning Strike")


def test_english_returns_the_english_name(db, strike):
    translation.activate("en")
    assert card_name(strike) == "Lightning Strike"


def test_french_uses_the_stored_translation(db, strike):
    CardName.objects.create(card=strike, lang="fr", name="Frappe foudroyante")
    translation.activate("fr")
    assert card_name(strike) == "Frappe foudroyante"


def test_language_without_translation_falls_back_to_english(db, strike):
    translation.activate("de")
    assert card_name(strike) == "Lightning Strike"


def test_missing_card_returns_the_fallback(db):
    translation.activate("fr")
    assert card_name(None, "card") == "card"


def test_card_without_name_returns_its_arena_id(db):
    anonymous = Card.objects.create(arena_id=777, name="")
    translation.activate("en")
    assert card_name(anonymous) == "#777"


def test_names_for_is_cached(db, strike):
    CardName.objects.create(card=strike, lang="fr", name="Frappe foudroyante")
    first = names_for("fr")
    second = names_for("fr")
    assert first is second
