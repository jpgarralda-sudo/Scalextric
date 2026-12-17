"""POST /api/calls/{id}/group and PUT /api/calls/{id}/incident. Claude is replaced; in memory only."""

import json

import pytest
from fastapi.testclient import TestClient

from app import call_grouping
from app.call_extraction import ExtractedCall, ExtractionError
from app.call_grouping import GroupingChoice
from app.data_source import DATA_DIR, CsvSource
from app.main import app
from tests.conftest import TEST_USER, logged_in_client

SCRIPT = {c["id"]: c for c in json.loads((DATA_DIR / "calls.json").read_text(encoding="utf-8"))["calls"]}

# What a correct extraction of each scripted call looks like
EXTRACTED = {
    "C01": {"caller_place": "Báguena", "direction": "ESE", "bearing": 112.5, "observed": ["smoke"]},
    "C03": {"caller_place": "Burbáguena", "direction": "N", "bearing": 0.0, "observed": ["smoke"]},
    "C07": {"target_place": "Báguena", "observed": ["road_closure"], "secondhand": True},
    "C08": {"caller_place": "Ojos Negros", "direction": "NE", "bearing": 45.0, "observed": ["smoke"]},
    "C14": {"caller_place": "Los Prados", "direction": "E", "bearing": 90.0, "observed": ["smoke"]},
    "C15": {"target_place": "Báguena", "observed": ["road_closure"], "secondhand": True},
}


def extraction_for(text: str) -> ExtractedCall:
    script_id = next(i for i, row in SCRIPT.items() if row["text"] == text)
    fields = {"caller_place": None, "target_place": None, "direction": "unknown", "bearing": None,
              "observed": [], "danger": [], "secondhand": False}
    return ExtractedCall(**(fields | EXTRACTED[script_id]))


def no_claude(*args, **kwargs):
    raise AssertionError("Claude must not be asked here")


@pytest.fixture
def source():
    return CsvSource()


@pytest.fixture
def client(source, monkeypatch):
    monkeypatch.setattr(call_grouping, "extract_call", lambda text, client=None: extraction_for(text))
    monkeypatch.setattr(call_grouping, "choose_incident", no_claude)
    yield logged_in_client(source)
    app.dependency_overrides.clear()


def receive(client, script_id: str) -> int:
    row = SCRIPT[script_id]
    body = {"code": script_id, "time": row["time"], "caller_lat": row["caller_lat"],
            "caller_lon": row["caller_lon"], "text": row["text"]}
    response = client.post("/api/calls", json=body)
    assert response.status_code == 201
    return response.json()["id"]


def group(client, call_id: int):
    return client.post(f"/api/calls/{call_id}/group")


def incidents(client) -> dict[int, dict]:
    return {i["id"]: i for i in client.get("/api/incidents").json()}


def assert_error(response, status_code, code):
    assert response.status_code == status_code
    detail = response.json()["detail"]
    assert detail["code"] == code and detail["message"]


def test_group_needs_session(client):
    assert_error(TestClient(app).post("/api/calls/1/group"), 401, "not_authenticated")


def test_unknown_call_is_404(client):
    assert_error(group(client, 99), 404, "call_not_found")


def test_first_fire_call_opens_ai_incident_without_asking_claude(client):
    call = group(client, receive(client, "C01")).json()
    assert call["observed_bearing"] == 112.5 and call["extraction"]["direction"] == "ESE"
    assert call["grouping_reason"] == "Sin incidentes cercanos: incidente nuevo."
    incident = incidents(client)[call["incident_id"]]
    assert (incident["origin"], incident["created_by"]) == ("ai", "ai")
    assert (incident["event_type"], incident["verification_status"]) == ("fire", "unverified")
    # The zone is centred 3 km ESE of Báguena, which is nearer Burbáguena: the municipality follows the estimate
    assert incident["municipality"] == "Burbáguena" and incident["description"] == SCRIPT["C01"]["text"]
    assert incident["radius_m"] > 0  # one direction only: a zone, not a point


def test_second_call_joins_chosen_candidate_and_relocates(client, source, monkeypatch):
    first = group(client, receive(client, "C03")).json()
    asked = []

    def choose(call, extraction, candidates, incidents, calls, client=None):
        asked.append([c.incident_id for c in candidates])
        return GroupingChoice(incident_id=first["incident_id"], reason="Mismo humo entre Báguena y Burbáguena.")

    monkeypatch.setattr(call_grouping, "choose_incident", choose)
    second = group(client, receive(client, "C14")).json()
    assert asked == [[first["incident_id"]]]
    assert second["incident_id"] == first["incident_id"]
    assert second["grouping_reason"] == "Mismo humo entre Báguena y Burbáguena."
    incident = incidents(client)[first["incident_id"]]
    assert incident["radius_m"] == 0  # two crossing directions: a point
    assert any(e["action"] == "incident.relocated" for e in source.list_audit())


def test_claude_null_opens_new_incident(client, monkeypatch):
    first = group(client, receive(client, "C03")).json()
    monkeypatch.setattr(call_grouping, "choose_incident",
                        lambda *a, **k: GroupingChoice(incident_id=None, reason="Otra columna de humo."))
    second = group(client, receive(client, "C14")).json()
    assert second["incident_id"] != first["incident_id"]
    assert second["grouping_reason"] == "Otra columna de humo."


def test_far_away_fire_is_new_without_asking_claude(client):
    first = group(client, receive(client, "C01")).json()
    far = group(client, receive(client, "C08")).json()  # Ojos Negros, about 35 km away
    assert far["incident_id"] != first["incident_id"]


def test_closure_rumours_share_one_incident_and_never_join_fire(client):
    fire = group(client, receive(client, "C01")).json()
    closure = group(client, receive(client, "C07")).json()
    again = group(client, receive(client, "C15")).json()
    assert closure["incident_id"] == again["incident_id"] != fire["incident_id"]
    assert again["grouping_reason"] == "Mismo municipio que un corte ya abierto."
    incident = incidents(client)[closure["incident_id"]]
    assert (incident["event_type"], incident["municipality"], incident["radius_m"]) == ("road_closure", "Báguena", 0)


def test_ai_failure_leaves_call_ungrouped(client, source, monkeypatch):
    def broken(text, client=None):
        raise ExtractionError("no valid extraction (stop_reason=max_tokens)")

    monkeypatch.setattr(call_grouping, "extract_call", broken)
    call_id = receive(client, "C01")
    assert_error(group(client, call_id), 502, "ai_failed")
    assert client.get("/api/calls").json()[0]["incident_id"] is None
    assert incidents(client) == {}
    entry = source.list_audit()[0]
    assert (entry["action"], entry["actor"], entry["entity_id"]) == ("call.grouping_failed", "ai", call_id)
    assert "ExtractionError" in entry["details"]["error"]


def test_grouping_twice_conflicts(client):
    call_id = receive(client, "C01")
    group(client, call_id)
    assert_error(group(client, call_id), 409, "call_already_grouped")


def test_audit_author_is_ai_with_requester(client, source):
    call = group(client, receive(client, "C01")).json()
    grouped = next(e for e in source.list_audit() if e["action"] == "call.grouped")
    assert grouped["actor"] == "ai" and grouped["reason"] == call["grouping_reason"]
    assert grouped["details"] == {"incident_id": call["incident_id"], "requested_by": TEST_USER, "new_incident": True}
    created = next(e for e in source.list_audit() if e["action"] == "incident.created")
    assert created["actor"] == "ai" and created["details"]["requested_by"] == TEST_USER


# --- Grouping by hand: PUT /api/calls/{id}/incident ---

MANUAL = {"event_type": "fire", "municipality": "Báguena", "lat": 41.04, "lon": -1.35}


def move(client, call_id: int, incident_id: int | None, reason: str | None = None):
    return client.put(f"/api/calls/{call_id}/incident", json={"incident_id": incident_id, "reason": reason})


def test_move_needs_session(client):
    assert_error(TestClient(app).put("/api/calls/1/incident", json={"incident_id": None}), 401, "not_authenticated")


def test_move_call_between_incidents_recalculates_both(client, monkeypatch):
    first = group(client, receive(client, "C03")).json()
    monkeypatch.setattr(call_grouping, "choose_incident",
                        lambda call, extraction, candidates, *a, **k: GroupingChoice(
                            incident_id=candidates[0].incident_id, reason="Mismo humo."))
    second = group(client, receive(client, "C14")).json()
    assert incidents(client)[first["incident_id"]]["radius_m"] == 0
    monkeypatch.setattr(call_grouping, "choose_incident",
                        lambda *a, **k: GroupingChoice(incident_id=None, reason="Otro."))
    other = group(client, receive(client, "C01")).json()
    moved = move(client, second["id"], other["incident_id"], "Es el mismo que el de Báguena")
    assert moved.status_code == 200 and moved.json()["incident_id"] == other["incident_id"]
    after = incidents(client)
    assert after[first["incident_id"]]["radius_m"] > 0  # one direction left: back to a zone
    assert after[other["incident_id"]]["radius_m"] == 0  # two crossing directions now


def test_ungroup_call(client, source):
    call = group(client, receive(client, "C01")).json()
    moved = move(client, call["id"], None).json()
    assert moved["incident_id"] is None and moved["grouping_reason"] == "Agrupada a mano"
    incident = incidents(client)[call["incident_id"]]
    assert incident["lat"] is None and incident["radius_m"] is None  # no calls left: not located


def test_move_to_closed_incident_conflicts(client):
    call = group(client, receive(client, "C01")).json()
    closed = client.post("/api/incidents", json=MANUAL).json()
    client.post(f"/api/incidents/{closed['id']}/close", json={"reason": "Falsa alarma"})
    assert_error(move(client, call["id"], closed["id"]), 409, "incident_closed")
    assert client.get("/api/calls").json()[0]["incident_id"] == call["incident_id"]


def test_move_to_missing_incident_is_404(client):
    call = group(client, receive(client, "C01")).json()
    assert_error(move(client, call["id"], 99), 404, "incident_not_found")
    assert client.get("/api/calls").json()[0]["incident_id"] == call["incident_id"]


def test_move_unknown_call_is_404(client):
    assert_error(move(client, 99, None), 404, "call_not_found")


def test_manual_incident_point_never_moves(client, source):
    manual = client.post("/api/incidents", json=MANUAL).json()
    call_id = receive(client, "C03")
    assert move(client, call_id, manual["id"], "Lo vi yo").status_code == 200
    after = incidents(client)[manual["id"]]
    assert (after["lat"], after["lon"], after["radius_m"]) == (41.04, -1.35, 0)
    assert not any(e["action"] == "incident.relocated" for e in source.list_audit())


def test_regroup_audit_has_person_and_reason(client, source):
    call = group(client, receive(client, "C01")).json()
    manual = client.post("/api/incidents", json=MANUAL).json()
    moved = move(client, call["id"], manual["id"], "  Mismo humo  ").json()
    assert moved["grouping_reason"] == "Agrupada a mano: Mismo humo"
    entry = next(e for e in source.list_audit() if e["action"] == "call.regrouped")
    assert (entry["actor"], entry["reason"]) == (TEST_USER, "Mismo humo")
    assert entry["details"] == {"from": call["incident_id"], "to": manual["id"]}


def test_move_rejects_unknown_fields(client):
    call_id = receive(client, "C01")
    response = client.put(f"/api/calls/{call_id}/incident", json={"incident_id": None, "actor": "x"})
    assert_error(response, 422, "invalid_request")


# --- Fixes after the real run and the review ---

EXTRACTED |= {
    "C04": {"caller_place": "San Martín del Río", "direction": "E", "bearing": 90.0, "observed": ["smoke"]},
    "C15": {"target_place": "carretera de Báguena", "observed": ["road_closure"], "secondhand": True},
}


def test_call_whose_line_of_sight_misses_the_fire_opens_another(client, monkeypatch):
    monkeypatch.setattr(call_grouping, "choose_incident",
                        lambda call, extraction, candidates, *a, **k: GroupingChoice(
                            incident_id=candidates[0].incident_id, reason="Mismo humo."))
    first = group(client, receive(client, "C03")).json()
    group(client, receive(client, "C14"))  # now a point near F1
    other = group(client, receive(client, "C04")).json()  # looks east from San Martín: misses F1 by 3.5 km
    assert other["incident_id"] != first["incident_id"]
    assert other["grouping_reason"] == "Sin incidentes cercanos: incidente nuevo."


def test_invalid_ai_output_is_a_502(client, source, monkeypatch):
    def invalid(text, client=None):
        return GroupingChoice.model_validate({})  # raises pydantic.ValidationError

    monkeypatch.setattr(call_grouping, "extract_call", invalid)
    call_id = receive(client, "C01")
    assert_error(group(client, call_id), 502, "ai_failed")
    assert source.list_audit()[0]["action"] == "call.grouping_failed"


def test_ai_fire_municipality_follows_the_estimated_position(client):
    # The caller is in Burbáguena; the zone is centred 3 km north of it, which is nearer Báguena
    call = group(client, receive(client, "C03")).json()
    assert incidents(client)[call["incident_id"]]["municipality"] == "Báguena"
