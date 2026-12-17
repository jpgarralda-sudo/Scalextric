from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.data_source import CsvSource, get_source
from app.main import app
from tests.conftest import TEST_USER, logged_in_client
from tests.test_incidents import BASES, MUNICIPALITIES, PERSONNEL, VEHICLES, assert_error

# Calamocha to Báguena, [lon, lat]. The area is these two towns plus 0.1 degrees:
# lat 40.8139..41.1408, lon -1.4586..-1.1952
SEGMENT = {"type": "LineString", "coordinates": [[-1.2952, 40.9139], [-1.3586, 41.0408]]}
CLOSURE = {"description": "Carretera de Báguena cortada por el fuego", "segment": SEGMENT}


@pytest.fixture
def source(tmp_path):
    files = {"municipalities.csv": MUNICIPALITIES, "bases.csv": BASES, "vehicles.csv": VEHICLES,
             "personnel.csv": PERSONNEL}
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    source = CsvSource(tmp_path)
    source.create_call({"code": "C01", "received_at": datetime.now(timezone.utc), "text": "La carretera está cortada",
                        "caller_lat": 41.04, "caller_lon": -1.35}, "SIM-T01")
    return source


@pytest.fixture
def client(source):
    yield logged_in_client(source)
    app.dependency_overrides.clear()


def create(client, **changes):
    response = client.post("/api/road-closures", json={**CLOSURE, **changes})
    assert response.status_code == 201, response.json()
    return response.json()


def verify(client, closure_id, **body):
    return client.post(f"/api/road-closures/{closure_id}/verification", json=body)


def test_create_starts_unverified_and_is_listed(client):
    closure = create(client, call_id=1)

    assert closure["verification_status"] == "unverified"
    assert closure["segment"] == SEGMENT
    assert closure["call_id"] == 1
    assert closure["verification_source"] is None and closure["verified_by"] is None
    assert client.get("/api/road-closures").json() == [closure]


def test_segment_and_call_are_optional(client):
    closure = create(client, segment=None)

    assert closure["segment"] is None and closure["call_id"] is None


def test_author_comes_from_session_not_body(client):
    assert client.post("/api/road-closures", json={**CLOSURE, "actor": "OP-01"}).status_code == 422


def test_blank_description_rejected(client):
    assert client.post("/api/road-closures", json={**CLOSURE, "description": "   "}).status_code == 422


def test_unknown_call(client):
    assert_error(client.post("/api/road-closures", json={**CLOSURE, "call_id": 99}), 422, "unknown_call")


@pytest.mark.parametrize("segment", [
    {"type": "Point", "coordinates": [-1.2952, 40.9139]},
    {"type": "LineString", "coordinates": [[-1.2952, 40.9139]]},  # one point is not a line
    {"type": "LineString", "coordinates": [[-1.2952, 40.9139, 900], [-1.3586, 41.0408, 900]]},
    {"type": "LineString", "coordinates": [["-1.2952", "40.9139"], [-1.3586, 41.0408]]},
    {"type": "LineString", "coordinates": [[-1.2952, 40.9139], [-1.3586, 41.0408]], "extra": 1},
])
def test_malformed_segment_rejected(client, segment):
    assert client.post("/api/road-closures", json={**CLOSURE, "segment": segment}).status_code == 422


def test_swapped_lat_lon_is_outside(client):
    swapped = {"type": "LineString", "coordinates": [[40.9139, -1.2952], [41.0408, -1.3586]]}

    assert_error(client.post("/api/road-closures", json={**CLOSURE, "segment": swapped}), 422, "outside_area")


def test_segment_near_the_area_limit(client):
    corner = [-1.458, 41.140]  # just inside the north-west corner of the area
    inside = {"type": "LineString", "coordinates": [[-1.2952, 40.9139], corner]}
    assert create(client, segment=inside)["segment"] == inside

    # A stretch that runs on past the limit is rejected whole: the operator draws only the part inside
    beyond = {"type": "LineString", "coordinates": [[-1.2952, 40.9139], corner, [-1.47, 41.16]]}
    assert_error(client.post("/api/road-closures", json={**CLOSURE, "segment": beyond}), 422, "outside_area")


def test_confirm_needs_source(client):
    closure = create(client)
    assert verify(client, closure["id"], status="confirmed").status_code == 422
    assert verify(client, closure["id"], status="confirmed", source="  ").status_code == 422

    confirmed = verify(client, closure["id"], status="confirmed", source="Patrulla en la carretera").json()

    assert confirmed["verification_status"] == "confirmed"
    assert confirmed["verification_source"] == "Patrulla en la carretera"
    assert confirmed["verified_by"] == TEST_USER and confirmed["verified_at"]


def test_dismiss_and_back_need_reason(client):
    closure = create(client)
    assert verify(client, closure["id"], status="dismissed").status_code == 422

    dismissed = verify(client, closure["id"], status="dismissed", reason="La carretera está abierta").json()
    assert dismissed["verification_status"] == "dismissed" and dismissed["verified_by"] == TEST_USER

    assert verify(client, closure["id"], status="unverified").status_code == 422
    back = verify(client, closure["id"], status="unverified", reason="Nueva llamada lo vuelve a citar").json()
    assert back["verification_status"] == "unverified" and back["verified_by"] is None


def test_same_status_conflict(client):
    closure = create(client)

    assert_error(verify(client, closure["id"], status="unverified", reason="Por si acaso"), 409, "same_status")


def test_missing_closure_is_404(client):
    assert_error(verify(client, 999, status="confirmed", source="Patrulla"), 404, "road_closure_not_found")


def test_every_action_is_audited(client, source):
    closure = create(client, call_id=1)
    verify(client, closure["id"], status="confirmed", source="Patrulla en la carretera")
    verify(client, closure["id"], status="dismissed", reason="Ya han abierto")

    rows = [row for row in source.audit if row["entity_type"] == "road_closure"]

    assert [row["action"] for row in rows] == ["road_closure.created", "road_closure.verified",
                                                "road_closure.verified"]
    assert all(row["actor"] == TEST_USER and row["entity_id"] == closure["id"] for row in rows)
    assert rows[0]["details"] == {"call_id": 1}
    assert rows[1]["details"] == {"from": "unverified", "to": "confirmed", "source": "Patrulla en la carretera"}
    assert rows[2]["reason"] == "Ya han abierto"


def test_requires_session(source):
    app.dependency_overrides[get_source] = lambda: source
    try:
        client = TestClient(app)
        assert client.get("/api/road-closures").status_code == 401
        assert client.post("/api/road-closures", json=CLOSURE).status_code == 401
    finally:
        app.dependency_overrides.clear()
