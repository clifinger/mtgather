import pytest
from django.utils import translation

from mtgather.models import Card, CardName
from mtgather.templatetags.cardnames import (
    card_image,
    card_name,
    clear_cache,
    entries_for,
)


@pytest.fixture(autouse=True)
def fresh_cache():
    clear_cache()
    yield
    clear_cache()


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


def test_french_uses_the_local_image(db, strike):
    CardName.objects.create(
        card=strike, lang="fr", name="Frappe foudroyante", image_url="https://img/fr.jpg"
    )
    translation.activate("fr")
    assert card_image(strike) == "https://img/fr.jpg"


def test_english_falls_back_to_the_card_image(db):
    card = Card.objects.create(arena_id=7, name="Lightning Strike", image_url="https://img/en.jpg")
    CardName.objects.create(
        card=card, lang="fr", name="Frappe foudroyante", image_url="https://img/fr.jpg"
    )
    translation.activate("en")
    assert card_image(card) == "https://img/en.jpg"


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


def test_entries_for_is_cached(db, strike):
    CardName.objects.create(card=strike, lang="fr", name="Frappe foudroyante")
    first = entries_for("fr")
    second = entries_for("fr")
    assert first is second
