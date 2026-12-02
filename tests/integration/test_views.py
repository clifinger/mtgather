import pytest
from django.urls import reverse

from mtgather.models import CardName, Deck

pytestmark = pytest.mark.django_db


@pytest.fixture
def populated(event, match):
    CardName.objects.create(card=event.card, lang="fr", name="Frappe foudroyante")
    return match


def test_dashboard_renders(client, populated):
    response = client.get(reverse("mtgather:dashboard"))
    assert response.status_code == 200
    assert "Taux de victoire" not in response.content.decode()


def test_match_list_renders(client, populated):
    response = client.get(reverse("mtgather:list"))
    assert response.status_code == 200


def test_match_detail_renders_the_timeline(client, populated):
    response = client.get(reverse("mtgather:detail", args=[populated.pk]))
    body = response.content.decode()
    assert response.status_code == 200
    assert "Lightning Strike" in body


def test_match_detail_shows_french_names(client, populated):
    client.post(reverse("set_language"), {"language": "fr", "next": "/"})
    response = client.get(reverse("mtgather:detail", args=[populated.pk]))
    assert "Frappe foudroyante" in response.content.decode()


def test_deck_pages(client):
    deck = Deck.objects.create(name="Red Mono", colors="R")
    assert client.get(reverse("mtgather:decks")).status_code == 200
    assert client.get(reverse("mtgather:deck_detail", args=[deck.pk])).status_code == 200


def test_decks_list_with_several_decks(client, card):
    first = Deck.objects.create(name="Red Mono", colors="R")
    second = Deck.objects.create(name="Blue Mono", colors="U")
    first.cards.create(card=card, count=4)
    second.cards.create(card=card, count=2)
    response = client.get(reverse("mtgather:decks"))
    assert response.status_code == 200
    assert response.context["rows"][0]["cards"] >= 1


def test_unknown_match_is_a_404(client):
    assert client.get(reverse("mtgather:detail", args=[999999])).status_code == 404
