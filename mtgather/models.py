from django.db import models


class DeckCard(models.Model):
    deck = models.ForeignKey("Deck", on_delete=models.CASCADE, related_name="cards")
    card = models.ForeignKey("Card", on_delete=models.CASCADE, related_name="in_decks")
    count = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["-count"]

    def __str__(self):
        return "%s x%s" % (self.card, self.count)


class Deck(models.Model):
    name = models.CharField(max_length=80, unique=True)
    arena_id = models.CharField(max_length=40, blank=True)
    colors = models.CharField(max_length=8, blank=True)
    image_url = models.URLField(max_length=400, blank=True)
    archetype = models.CharField(max_length=60, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Card(models.Model):
    arena_id = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=120, blank=True)
    rarity = models.CharField(max_length=12, blank=True)
    mana_cost = models.CharField(max_length=32, blank=True)
    type_line = models.CharField(max_length=120, blank=True)
    colors = models.CharField(max_length=8, blank=True)
    image_url = models.URLField(max_length=400, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name or "Carte %s" % self.arena_id


class Match(models.Model):
    WIN = "win"
    LOSS = "loss"
    VOID = "void"
    RESULT_CHOICES = [(WIN, "Win"), (LOSS, "Loss"), (VOID, "Void")]

    match_id = models.CharField(max_length=64, unique=True)
    deck = models.ForeignKey(
        Deck, null=True, blank=True, on_delete=models.SET_NULL, related_name="matches"
    )
    result = models.CharField(max_length=4, choices=RESULT_CHOICES)
    turns = models.PositiveSmallIntegerField(default=0)
    life_for = models.SmallIntegerField(default=0)
    life_against = models.SmallIntegerField(default=0)
    games = models.PositiveSmallIntegerField(default=1)
    concedes = models.PositiveSmallIntegerField(default=0)
    source = models.CharField(max_length=20, default="steam")
    played_at = models.DateTimeField(auto_now_add=True)
    note = models.TextField(blank=True)

    class Meta:
        ordering = ["-played_at", "-id"]

    @property
    def margin(self):
        return self.life_for - self.life_against

    @property
    def is_win(self):
        return self.result == self.WIN


class MatchCard(models.Model):
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="cards")
    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="appearances")
    count = models.PositiveSmallIntegerField(default=1)
    mine = models.BooleanField(default=True)

    class Meta:
        ordering = ["-count"]

    def __str__(self):
        return "%s x%s" % (self.card, self.count)


class MatchEvent(models.Model):
    LAND = "land"
    CREATURE = "creature"
    SPELL = "spell"
    PERMANENT = "permanent"
    DAMAGE = "damage"
    DEATH = "death"
    CONCEDE = "concede"
    KIND_CHOICES = [
        (LAND, "Land played"),
        (CREATURE, "Creature played"),
        (SPELL, "Spell cast"),
        (PERMANENT, "Permanent played"),
        (DAMAGE, "Damage"),
        (DEATH, "Death"),
        (CONCEDE, "Concede"),
    ]

    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="events")
    turn = models.PositiveSmallIntegerField(default=0)
    seat = models.PositiveSmallIntegerField(default=1)
    mine = models.BooleanField(default=True)
    kind = models.CharField(max_length=12, choices=KIND_CHOICES)
    card = models.ForeignKey(
        Card, null=True, blank=True, on_delete=models.SET_NULL, related_name="events"
    )
    order = models.PositiveIntegerField(default=0)
    target = models.ForeignKey(
        Card, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    target_seat = models.SmallIntegerField(null=True, blank=True)
    amount = models.SmallIntegerField(null=True, blank=True)
    implicit = models.BooleanField(default=False)

    class Meta:
        ordering = ["turn", "order"]

    def __str__(self):
        return "T%s %s %s" % (self.turn, self.kind, self.card)

class OwnedCard(models.Model):
    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="owned")
    count = models.PositiveIntegerField(default=0)
    foil = models.BooleanField(default=False)

    class Meta:
        ordering = ["-count"]
        constraints = [
            models.UniqueConstraint(fields=["card", "foil"], name="unique_owned_card"),
        ]

    def __str__(self):
        return "%s x%s" % (self.card, self.count)


class InventorySnapshot(models.Model):
    taken_at = models.DateTimeField(auto_now_add=True)
    gold = models.IntegerField(default=0)
    gems = models.IntegerField(default=0)
    vault = models.IntegerField(default=0)
    wc_common = models.IntegerField(default=0)
    wc_uncommon = models.IntegerField(default=0)
    wc_rare = models.IntegerField(default=0)
    wc_mythic = models.IntegerField(default=0)
    wc_track = models.IntegerField(default=0)

    class Meta:
        ordering = ["-taken_at"]

    def __str__(self):
        return "inventory %s" % self.taken_at


class CardName(models.Model):
    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="names")
    lang = models.CharField(max_length=8)
    name = models.CharField(max_length=120)
    image_url = models.URLField(max_length=400, blank=True)

    class Meta:
        unique_together = ("card", "lang")
        indexes = [models.Index(fields=["lang"])]

    def __str__(self):
        return "%s (%s)" % (self.name, self.lang)
