import json

from mtgather.management.commands.import_log import (
    detect_team,
    payloads,
    players_before,
    seat_by_match,
)

RAW = '''[UnityCrossThreadLogger]{"gameStateMessage":{"gameStateId":1,"gameObjects":[{"grpId":12}],"players":[{"systemSeatId":1}]}}
[UnityCrossThreadLogger]{"authenticateResponse":{"clientId":"abc-123","screenName":"tester"}}
[UnityCrossThreadLogger]{"reservedPlayers":[{"userId":"abc-123","playerName":"tester","systemSeatId":2},{"userId":"zzz","playerName":"other","systemSeatId":1}],"matchId":"12345678-1111-2222-3333-444455556666"}
[UnityCrossThreadLogger]{"gameStateMessage":{"gameStateId":2,"nested":{"a":{"b":1}}}}
[UnityCrossThreadLogger]{"finalMatchResult":{"matchId":"12345678-1111-2222-3333-444455556666","resultList":[{"winningTeamId":2}]}}
'''


def test_payloads_returns_every_message_in_order():
    found = list(payloads(RAW))
    assert [kind for _, kind, _ in found] == ["gameStateMessage", "gameStateMessage", "finalMatchResult"]


def test_payloads_extracts_balanced_json_with_nested_objects():
    _, kind, body = list(payloads(RAW))[1]
    payload = json.loads(body)
    assert kind == "gameStateMessage"
    assert payload["nested"] == {"a": {"b": 1}}
    assert payload["gameStateId"] == 2


def test_payloads_ignores_unterminated_object():
    assert list(payloads('{"gameStateMessage":{"gameStateId":1')) == []


def test_players_before_reads_the_closest_array():
    offset = RAW.index('"reservedPlayers"') + 20
    assert players_before(RAW, offset) == [{"systemSeatId": 1}]


def test_players_before_without_players_returns_empty():
    assert players_before("nothing here", 5) == []


def test_detect_team_maps_client_id_to_seat():
    assert detect_team(RAW) == 2


def test_detect_team_without_client_id_is_none():
    assert detect_team('{"reservedPlayers":[]}') is None


def test_seat_by_match_uses_the_reserved_players_identity():
    seats = seat_by_match(RAW)
    assert seats == {"12345678-1111-2222-3333-444455556666": 2}


def test_seat_by_match_without_identity_is_empty():
    assert seat_by_match('{"reservedPlayers":[{"systemSeatId":1}],"matchId":"x"}') == {}
