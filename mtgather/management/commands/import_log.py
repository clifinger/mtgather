import hashlib
import json
import os
import re

from django.core.management import call_command
from django.core.management.base import BaseCommand

from mtgather.models import Card, Match, MatchCard, MatchEvent

LOG_CANDIDATES = [
    os.environ.get("MTGATHER_LOG", ""),
    "~/.local/share/mtga-standalone/pfx/drive_c/users/julien/AppData/LocalLow/"
    "Wizards Of The Coast/MTGA/Player.log",
    "~/.local/share/Steam/steamapps/compatdata/2141910/pfx/drive_c/users/steamuser/"
    "AppData/LocalLow/Wizards Of The Coast/MTGA/Player.log",
]

STATE = os.path.expanduser("~/.local/share/mtga-launch/tracker.json")


PAYLOAD = re.compile(r'"(gameStateMessage|finalMatchResult)"\s*:\s*\{')


def payloads(raw):
    for m in PAYLOAD.finditer(raw):
        brace = raw.index("{", m.end() - 1)
        depth = 0
        for j in range(brace, len(raw)):
            if raw[j] == "{":
                depth += 1
            elif raw[j] == "}":
                depth -= 1
                if depth == 0:
                    yield m.start(), m.group(1), raw[brace : j + 1]
                    break


def players_before(raw, offset):
    idx = raw.rfind('"players":', 0, offset)
    if idx < 0:
        return []
    start = raw.index("[", idx)
    depth = 0
    for j in range(start, len(raw)):
        if raw[j] == "[":
            depth += 1
        elif raw[j] == "]":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(raw[start : j + 1])
                except Exception:
                    return []
    return []


def detect_team(raw):
    client = re.search(r'"clientId"\s*:\s*"([^"]+)"', raw)
    if not client:
        return None
    for hit in re.finditer(r'"userId"\s*:\s*"%s"' % re.escape(client.group(1)), raw):
        window = raw[hit.end(): hit.end() + 400]
        seat = re.search(r'"systemSeatId"\s*:\s*(\d+)', window)
        team = re.search(r'"teamId"\s*:\s*(\d+)', window)
        if seat:
            value = int(seat.group(1))
        elif team:
            value = int(team.group(1))
        else:
            continue
        if value in (1, 2):
            return value
    return None


def seat_by_match(raw):
    screen = re.search(r'"screenName"\s*:\s*"([^"]+)"', raw)
    client = re.search(r'"clientId"\s*:\s*"([^"]+)"', raw)
    identity = None
    if screen:
        identity = ("playerName", screen.group(1))
    elif client:
        identity = ("userId", client.group(1))

    seats = {}
    for hit in re.finditer(r'"reservedPlayers"\s*:\s*\[', raw):
        cursor = hit.end() - 1
        depth = 0
        for index in range(cursor, len(raw)):
            char = raw[index]
            if char == "[":
                depth += 1
            elif char == "]":
                depth -= 1
                if depth == 0:
                    try:
                        players = json.loads(raw[cursor : index + 1])
                    except ValueError:
                        players = []
                    break
        else:
            continue
        tail = raw[index : index + 400]
        match = re.search(r'"matchId"\s*:\s*"([0-9a-f-]{36})"', tail)
        if not match or not identity:
            continue
        for player in players:
            if player.get(identity[0]) != identity[1]:
                continue
            seat = player.get("systemSeatId") or player.get("teamId")
            if seat in (1, 2):
                seats[match.group(1)] = seat
            break
    return seats


class Command(BaseCommand):
    help = "Import matches, cards seen and the timeline from Player.log"

    def add_arguments(self, parser):
        parser.add_argument("--log", default=None)
        parser.add_argument("--team", type=int, default=None)
        parser.add_argument("--rebuild", action="store_true")

    def handle(self, *args, **options):
        team = options["team"]

        path = os.path.expanduser(options["log"]) if options["log"] else None
        if path is None:
            for candidate in LOG_CANDIDATES:
                candidate = os.path.expanduser(candidate)
                if os.path.exists(candidate) and os.path.getsize(candidate) > 20000:
                    path = candidate
                    break
        if not path:
            self.stderr.write("no usable log found")
            return

        raw = open(path, encoding="utf-8", errors="replace").read()
        source = "mtga" if "mtga-standalone" in path else "archive"

        detected = detect_team(raw)
        if detected:
            if team is not None and team != detected:
                self.stdout.write(
                    "warning: --team %d ignored, the log says team %d"
                    % (team, detected)
                )
            team = detected
            self.stdout.write("seat detected: team %d" % team)
        if team is None and os.path.exists(STATE):
            try:
                team = json.load(open(STATE)).get("mon_equipe")
            except Exception:
                team = None
        team = team or 1

        objects = {}
        events = []
        seen_cards = {}
        turn = 0
        created = 0
        seen_keys = set()
        seen_msgs = set()
        zones = {}
        controllers = {}
        names = {}
        resolution = {}
        segment_start = 0
        seats = seat_by_match(raw)

        for offset, kind, blob in payloads(raw):
            try:
                data = json.loads(blob)
            except Exception:
                continue

            if kind == "gameStateMessage":
                digest = hashlib.md5(blob.encode("utf-8", "ignore")).hexdigest()
                if digest in seen_msgs:
                    continue
                seen_msgs.add(digest)
                for obj in data.get("gameObjects") or []:
                    iid, grp = obj.get("instanceId"), obj.get("grpId")
                    if iid and grp:
                        objects[iid] = grp
                    if iid and obj.get("controllerSeatId"):
                        controllers[iid] = obj["controllerSeatId"]
                    if obj.get("type") == "GameObjectType_Token" and grp and isinstance(obj.get("name"), int):
                        parts = []
                        power = (obj.get("power") or {}).get("value")
                        toughness = (obj.get("toughness") or {}).get("value")
                        if power is not None and toughness is not None:
                            parts.append("%s/%s" % (power, toughness))
                        for subtype in obj.get("subtypes") or []:
                            parts.append(subtype.replace("SubType_", ""))
                        if parts:
                            names.setdefault(("grp", grp), " ".join(parts) + " token")
                    if isinstance(obj.get("name"), str) and obj["name"]:
                        if iid:
                            names[iid] = obj["name"]
                        if grp:
                            if names.get(("grp", grp), "").endswith(" token"):
                                names[("grp", grp)] = obj["name"]
                            else:
                                names.setdefault(("grp", grp), obj["name"])
                    if obj.get("type") == "GameObjectType_Card" and grp:
                        seat = obj.get("ownerSeatId") or obj.get("controllerSeatId") or 0
                        seen_cards.setdefault(seat, {}).setdefault(grp, set()).add(iid)
                info = data.get("turnInfo") or {}
                if info.get("turnNumber"):
                    turn = info["turnNumber"]
                else:
                    for player in data.get("players") or []:
                        if player.get("turnNumber"):
                            turn = player["turnNumber"]
                            break
                for ann in data.get("annotations") or []:
                    atypes = ann.get("type") or []
                    details = {}
                    for d in ann.get("details") or []:
                        values = d.get("valueInt32") or []
                        if values:
                            details[d.get("key")] = values[0]
                            continue
                        strings = d.get("valueString") or []
                        if strings:
                            details[d.get("key")] = strings[0]
                    source = ann.get("affectorId") or 0
                    affected = ann.get("affectedIds") or []
                    owner = controllers.get(source) or 0
                    if "AnnotationType_ResolutionStart" in atypes:
                        spell_grp = details.get("grpid")
                        index = None
                        for position in range(len(events) - 1, -1, -1):
                            if events[position]["kind"] == "spell" and events[position]["grp"] == spell_grp:
                                index = position
                                break
                        resolution = {
                            "grp": spell_grp,
                            "instance": ann.get("affectorId"),
                            "index": index,
                        }
                        continue
                    if "AnnotationType_ResolutionComplete" in atypes:
                        resolution = {}
                        continue
                    if "AnnotationType_DamageDealt" in atypes and details.get("damage"):
                        for victim in affected or [None]:
                            key = ("damage", ann.get("id"), victim)
                            if key in seen_keys:
                                continue
                            seen_keys.add(key)
                            events.append(
                                {
                                    "turn": turn,
                                    "seat": owner,
                                    "kind": "damage",
                                    "grp": objects.get(source),
                                    "target": objects.get(victim),
                                    "victim": None if victim in objects else victim,
                                    "amount": details.get("damage"),
                                    "order": len(events),
                                }
                            )
                    dies = details.get("category") in ("Destroy", "SBA_Damage", "Sacrifice")
                    if "AnnotationType_ZoneTransfer" in atypes and dies and affected:
                        key = ("death", ann.get("id"))
                        if key in seen_keys:
                            continue
                        seen_keys.add(key)
                        dead = affected[0]
                        quitte_le_champ = details.get("zone_src") == 28
                        attribue = quitte_le_champ or any(
                            ev["kind"] == "damage"
                            and ev["target"] == objects.get(dead)
                            and ev["turn"] == turn
                            for ev in events[-12:]
                        )
                        if (
                            resolution.get("index") is not None
                            and dead != resolution.get("instance")
                            and not events[resolution["index"]].get("target")
                        ):
                            events[resolution["index"]]["target"] = objects.get(dead)
                            attribue = True
                        holder = controllers.get(dead) or 0
                        events.append(
                            {
                                "turn": turn,
                                "seat": holder,
                                "kind": "death",
                                "grp": objects.get(dead),
                                "target": None,
                                "target_seat": None,
                                "amount": None,
                                "implicit": attribue,
                                "order": len(events),
                            }
                        )

                for obj in data.get("gameObjects") or []:
                    if obj.get("type") != "GameObjectType_Card":
                        continue
                    iid, zone = obj.get("instanceId"), obj.get("zoneId")
                    if iid is None or zone is None:
                        continue
                    previous = zones.get(iid)
                    zones[iid] = zone
                    if zone == previous:
                        continue
                    card_types = obj.get("cardTypes") or []
                    if zone == 27 and previous != 27:
                        if "CardType_Instant" in card_types or "CardType_Sorcery" in card_types:
                            mapped = "spell"
                        else:
                            continue
                    elif zone == 28 and previous != 28:
                        if "CardType_Land" in card_types:
                            mapped = "land"
                        elif "CardType_Creature" in card_types:
                            mapped = "creature"
                        else:
                            mapped = "permanent"
                    else:
                        continue
                    key = (mapped, iid)
                    if key in seen_keys:
                        continue
                    seen_keys.add(key)
                    events.append(
                        {
                            "turn": turn,
                            "seat": obj.get("controllerSeatId") or obj.get("ownerSeatId") or 0,
                            "kind": mapped,
                            "grp": obj.get("grpId"),
                            "order": len(events),
                        }
                    )
                continue

            fmr = data.get("finalMatchResult", data)
            results = fmr.get("resultList") or []
            match_res = next((r for r in results if r.get("scope") == "MatchScope_Match"), {})
            game_res = [r for r in results if r.get("scope") == "MatchScope_Game"]
            mid = (fmr.get("matchId") or "").strip()
            if not mid:
                continue

            players = players_before(raw, offset)

            segment = events[segment_start:]
            segment_start = len(events)
            max_event_turn = max([ev["turn"] for ev in segment] or [0])
            max_player_turn = max([p.get("turnNumber") or 0 for p in players] or [0])
            turns = max(max_event_turn, max_player_turn)

            match_team = seats.get(mid) or team
            self.stdout.write("match %s: seat %d" % (mid[:8], match_team))
            mine = next((p for p in players if p.get("teamId") == match_team), {"lifeTotal": 0})
            theirs = next(
                (p for p in players if p.get("teamId") != match_team), {"lifeTotal": 0}
            )

            if (
                match_res.get("winningTeamId") is not None
                and any(r.get("reason") == "ResultReason_Concede" for r in game_res)
            ):
                winner = match_res.get("winningTeamId")
                loser = 3 - winner if winner in (1, 2) else 0
                events.append(
                    {
                        "turn": turns,
                        "seat": loser,
                        "kind": "concede",
                        "grp": None,
                        "target": None,
                        "target_seat": None,
                        "amount": None,
                        "order": len(events),
                    }
                )
                segment = events[segment_start:]
                segment_start = len(events)

            match, made = Match.objects.get_or_create(
                match_id=mid,
                defaults={
                    "result": (
                        Match.VOID
                        if match_res.get("winningTeamId") is None
                        else (
                            Match.WIN
                            if match_res.get("winningTeamId") == match_team
                            else Match.LOSS
                        )
                    ),
                    "turns": turns,
                    "life_for": max(mine.get("lifeTotal") or 0, -1),
                    "life_against": max(theirs.get("lifeTotal") or 0, -1),
                    "games": len(game_res) or 1,
                    "concedes": sum(
                        1 for r in game_res if r.get("reason") == "ResultReason_Concede"
                    ),
                    "source": source,
                },
            )
            if made:
                created += 1
            else:
                updated = []
                fields = {
                    "result": (
                        Match.VOID
                        if match_res.get("winningTeamId") is None
                        else (
                            Match.WIN
                            if match_res.get("winningTeamId") == match_team
                            else Match.LOSS
                        )
                    ),
                    "turns": turns,
                    "life_for": max(mine.get("lifeTotal") or 0, -1),
                    "life_against": max(theirs.get("lifeTotal") or 0, -1),
                    "games": len(game_res) or 1,
                }
                for name, value in fields.items():
                    if getattr(match, name) != value:
                        setattr(match, name, value)
                        updated.append(name)
                if updated:
                    match.save(update_fields=updated)
                    self.stdout.write("updated: %s" % ", ".join(updated))

            if options["rebuild"] or made:
                match.cards.all().delete()
                match.events.all().delete()
                for seat, cards in seen_cards.items():
                    for grp, instances in cards.items():
                        card, _ = Card.objects.get_or_create(arena_id=grp)
                        MatchCard.objects.create(
                            match=match,
                            card=card,
                            count=min(len(instances), 40),
                            mine=seat == match_team,
                        )
                bulk = []
                for ev in events:
                    card = None
                    if ev["grp"]:
                        card, _created_card = Card.objects.get_or_create(arena_id=ev["grp"])
                        label = names.get(("grp", ev["grp"]))
                        if not card.name and label:
                            card.name = label
                            card.save(update_fields=["name"])
                    target_card = None
                    if ev.get("target"):
                        target_card, _made_target = Card.objects.get_or_create(arena_id=ev["target"])
                        label = names.get(("grp", ev["target"]))
                        if label and not target_card.name:
                            target_card.name = label
                            target_card.save(update_fields=["name"])
                    victim = ev.get("victim")
                    target_seat = None if victim is None else 0 if victim == match_team else victim
                    bulk.append(
                        MatchEvent(
                            match=match,
                            turn=ev["turn"],
                            seat=ev["seat"],
                            mine=ev["seat"] == match_team,
                            kind=ev["kind"],
                            card=card,
                            order=ev["order"],
                            target=target_card,
                            target_seat=target_seat,
                            amount=ev.get("amount"),
                            implicit=ev.get("implicit", False),
                        )
                    )
                MatchEvent.objects.bulk_create(bulk, batch_size=500)

            objects, events, seen_cards, turn = {}, [], {}, 0
            zones, controllers, names, resolution = {}, {}, {}, {}
            seen_keys = set()
            seen_msgs = set()
        seen_msgs = set()

        try:
            call_command("sync_decks", log=path, verbosity=0)
        except Exception as exc:
            self.stderr.write("decks not assigned: %s" % exc)

        self.stdout.write("matches created: %d | log: %s" % (created, path))
