from dataclasses import dataclass

from django.db.models import Avg, Count, Min, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import Deck, InventorySnapshot, Match, MatchEvent, OwnedCard


@dataclass
class Stats:
    total: int
    wins: int
    losses: int
    win_rate: float
    avg_turns: float
    fastest_win: int | None
    streak: int
    streak_kind: str


def compute_stats(queryset):
    total = queryset.count()
    wins = queryset.filter(result=Match.WIN).count()
    mean_turns = queryset.aggregate(value=Avg("turns"))["value"]
    best_turns = queryset.filter(result=Match.WIN).aggregate(value=Min("turns"))["value"]
    streak, streak_kind = 0, "-"
    for match in queryset.order_by("-played_at", "-id")[:25]:
        kind = "win" if match.result == Match.WIN else "loss"
        if streak_kind == "-":
            streak, streak_kind = 1, kind
        elif streak_kind == kind:
            streak += 1
        else:
            break
    return Stats(
        total=total,
        wins=wins,
        losses=total - wins,
        win_rate=round(100 * wins / total, 1) if total else 0.0,
        avg_turns=round(mean_turns or 0, 1),
        fastest_win=best_turns,
        streak=streak,
        streak_kind=streak_kind,
    )


def dashboard(request):
    matches = Match.objects.select_related("deck").exclude(result=Match.VOID)
    by_deck = (
        Deck.objects.annotate(
            total=Count("matches"),
            wins=Count("matches", filter=Q(matches__result=Match.WIN)),
        )
        .filter(total__gt=0)
        .order_by("-total")
    )
    return render(
        request,
        "mtgather/dashboard.html",
        {
            "stats": compute_stats(matches),
            "by_deck": by_deck,
            "recent": matches[:10],
            "inventory": InventorySnapshot.objects.first(),
            "owned": OwnedCard.objects.count(),
            "nav": "dashboard",
        },
    )


def match_list(request):
    result = request.GET.get("result", "")
    deck_id = request.GET.get("deck", "")
    matches = Match.objects.select_related("deck")
    if result in (Match.WIN, Match.LOSS, Match.VOID):
        matches = matches.filter(result=result)
    if deck_id.isdigit():
        matches = matches.filter(deck_id=int(deck_id))
    return render(
        request,
        "mtgather/list.html",
        {
            "matches": matches[:200],
            "stats": compute_stats(matches),
            "decks": Deck.objects.all(),
            "current_result": result,
            "current_deck": deck_id,
            "nav": "matches",
        },
    )


def match_detail(request, pk):
    match = get_object_or_404(Match.objects.select_related("deck"), pk=pk)
    cards = match.cards.select_related("card").order_by("-count", "card__name")
    mine = [c for c in cards if c.mine]
    theirs = [c for c in cards if not c.mine]
    events = list(match.events.select_related("card", "target"))
    timeline = []
    deaths = {}
    for event in events:
        if event.kind == MatchEvent.DEATH and event.card_id:
            deaths.setdefault(event.card_id, (event.turn, event.order))
    dead_ids = set(deaths)
    fin = len(events)
    for index, event in enumerate(events):
        if event.kind == MatchEvent.CONCEDE:
            fin = index + 1
            break
    events = events[:fin]

    for event in events:
        position = (event.turn, event.order)
        died_at = deaths.get(event.card_id) if event.card_id else None
        event.dead = bool(died_at and died_at <= position)
        event.target_dead = bool(event.target_id in dead_ids)
        if event.implicit:
            continue
        if not timeline or timeline[-1]["turn"] != event.turn:
            timeline.append({"turn": event.turn, "items": []})
        timeline[-1]["items"].append(event)
    dernier_tour = timeline[-1]["turn"] if timeline else 0
    adversaire_fini = match.result == Match.WIN or (match.life_against == -1)
    for bloc in timeline:
        for event in bloc["items"]:
            event.enemy_dead = bool(
                adversaire_fini
                and event.target_seat is not None
                and event.target_seat != 0
                and event.turn == dernier_tour
            )

    opponent_colors = sorted(
        {c for mc in theirs for c in (mc.card.colors or "")}
    )
    return render(
        request,
        "mtgather/detail.html",
        {
            "match": match,
            "decks": Deck.objects.all(),
            "mine": mine,
            "theirs": theirs,
            "timeline": timeline,
            "opponent_colors": opponent_colors,
            "nav": "matches",
        },
    )


@require_POST
def set_deck(request, pk):
    match = get_object_or_404(Match, pk=pk)
    deck_id = request.POST.get("deck", "")
    match.deck = Deck.objects.filter(pk=int(deck_id)).first() if deck_id.isdigit() else None
    match.note = request.POST.get("note", "").strip()
    match.save(update_fields=["deck", "note"])
    return redirect("mtgather:detail", pk=match.pk)


@require_POST
def match_toggle_result(request, pk):
    match = get_object_or_404(Match, pk=pk)
    match.result = Match.LOSS if match.result == Match.WIN else Match.WIN
    match.save(update_fields=["result"])
    return redirect("mtgather:detail", pk=match.pk)

def decks(request):
    rows = []
    for deck in Deck.objects.annotate(total=Count("cards")).filter(total__gt=0):
        played = Match.objects.filter(deck=deck).exclude(result=Match.VOID)
        wins = played.filter(result=Match.WIN).count()
        rows.append(
            {
                "deck": deck,
                "cards": deck.cards.count(),
                "total_cards": sum(row["count"] for row in rows),
            "matches": played.count(),
                "wins": wins,
                "rate": round(100 * wins / played.count(), 1) if played.count() else 0.0,
            }
        )
    rows.sort(key=lambda row: (-row["matches"], row["deck"].name))
    return render(request, "mtgather/decks.html", {"rows": rows, "nav": "decks"})


def deck_detail(request, pk):
    deck = get_object_or_404(Deck, pk=pk)
    owned_by_name: dict[str, int] = {}
    for row in OwnedCard.objects.select_related("card"):
        owned_by_name[row.card.name] = owned_by_name.get(row.card.name, 0) + row.count

    grouped: dict[str, dict] = {}
    for entry in deck.cards.select_related("card"):
        card = entry.card
        if not card.name:
            continue
        slot = grouped.setdefault(
            card.name,
            {"name": card.name, "count": 0, "card": card, "rarity": card.rarity, "best": 0},
        )
        slot["count"] += entry.count
        if entry.count > slot["best"]:
            slot["best"] = entry.count
            slot["card"] = card
            slot["rarity"] = card.rarity

    missing = {"common": 0, "uncommon": 0, "rare": 0, "mythic": 0}
    rows = []
    for slot in sorted(grouped.values(), key=lambda item: (-item["count"], item["name"])):
        have = owned_by_name.get(slot["name"], 0)
        need = max(slot["count"] - have, 0)
        if need and slot["rarity"] in missing:
            missing[slot["rarity"]] += need
        rows.append({**slot, "have": have, "need": need})

    played = Match.objects.filter(deck=deck).exclude(result=Match.VOID)
    return render(
        request,
        "mtgather/deck.html",
        {
            "deck": deck,
            "rows": rows,
            "missing": missing,
            "total_missing": sum(missing.values()),
            "collection_known": bool(owned_by_name),
            "total_cards": sum(row["count"] for row in rows),
            "matches": played.count(),
            "wins": played.filter(result=Match.WIN).count(),
            "nav": "decks",
        },
    )
