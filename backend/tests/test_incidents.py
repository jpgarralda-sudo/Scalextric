import pytest
from fastapi.testclient import TestClient

from app.data_source import CsvSource, get_source
from app.incidents import Incident
from app.main import app
from tests.conftest import TEST_USER, logged_in_client

MUNICIPALITIES = "ine_code,name,lat,lon\n44050,Calamocha,40.9139,-1.2952\n44036,Báguena,41.0408,-1.3586\n"
BASES = "name,municipality_code,lat,lon\nBase A,44050,40.9,-1.3\n"
VEHICLES = "call_sign,type,min_crew,water_capacity_l,fuel_percent,base,status\n"
PERSONNEL = "call_sign,role,shift,base,vehicle,on_duty_since,status\n"

FIRE = {"event_type": "fire", "municipality": "Calamocha", "lat": 40.91, "lon": -1.29}


@pytest.fixture
def source(tmp_path):
    files = {"municipalities.csv": MUNICIPALITIES, "bases.csv": BASES, "vehicles.csv": VEHICLES,
             "personnel.csv": PERSONNEL}
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    return CsvSource(tmp_path)


@pytest.fixture
def client(source):
    yield logged_in_client(source)
    app.dependency_overrides.clear()


def assert_error(response, status_code, code):
    assert response.status_code == status_code
    detail = response.json()["detail"]
    assert detail["code"] == code and detail["message"]


def create(client, **changes):
    response = client.post("/api/incidents", json={**FIRE, **changes})
    assert response.status_code == 201, response.json()
    return response.json()


def test_create_returns_code_and_starts_unverified(client):
    incident = create(client)

    assert incident["code"] == "INC-0001"
    assert incident["event_type"] == "fire"
    assert incident["verification_status"] == "unverified"
    assert incident["origin"] == "manual"
    assert incident["created_by"] == TEST_USER
    assert incident["closed_at"] is None
    assert (incident["lat"], incident["lon"]) == (40.91, -1.29)


def test_create_other_needs_custom_type(client):
    assert client.post("/api/incidents", json={**FIRE, "event_type": "other"}).status_code == 422
    assert client.post("/api/incidents", json={**FIRE, "event_type": "other", "custom_type": "   "}).status_code == 422

    incident = create(client, event_type="other", custom_type="Fuga de gas")

    assert incident["custom_type"] == "Fuga de gas"


def test_custom_type_only_with_other(client):
    assert client.post("/api/incidents", json={**FIRE, "custom_type": "Fuga de gas"}).status_code == 422


def test_unknown_event_type_rejected(client):
    assert client.post("/api/incidents", json={**FIRE, "event_type": "volcano"}).status_code == 422


def test_unknown_municipality(client):
    assert_error(client.post("/api/incidents", json={**FIRE, "municipality": "Madrid"}), 422, "unknown_municipality")


def test_point_outside_area(client):
    response = client.post("/api/incidents", json={**FIRE, "lat": 40.34, "lon": -1.10})  # Teruel

    assert_error(response, 422, "outside_area")


def test_confirm_needs_source(client):
    incident = create(client)
    url = f"/api/incidents/{incident['id']}/verification"

    assert client.post(url, json={"status": "confirmed"}).status_code == 422
    response = client.post(url, json={"status": "confirmed", "source": "Agente en el lugar"})

    assert response.status_code == 200
    assert response.json()["verification_status"] == "confirmed"
    assert response.json()["verification_source"] == "Agente en el lugar"
    assert response.json()["verified_by"] == TEST_USER


def test_dismiss_and_back_need_reason(client):
    incident = create(client)
    url = f"/api/incidents/{incident['id']}/verification"
    client.post(url, json={"status": "confirmed", "source": "Agente en el lugar"})

    assert client.post(url, json={"status": "dismissed"}).status_code == 422
    dismissed = client.post(url, json={"status": "dismissed", "reason": "Era una quema autorizada"})
    assert dismissed.status_code == 200
    assert dismissed.json()["verification_source"] is None
    assert dismissed.json()["verified_by"] == TEST_USER

    back = client.post(url, json={"status": "unverified", "reason": "Descartado por error"})
    assert back.status_code == 200
    assert back.json()["verified_by"] is None
    assert back.json()["verified_at"] is None


def test_same_status_conflict(client):
    incident = create(client)

    response = client.post(f"/api/incidents/{incident['id']}/verification",
                           json={"status": "unverified", "reason": "Sin cambios"})

    assert_error(response, 409, "same_status")


def test_close_and_reopen(client):
    incident = create(client)
    url = f"/api/incidents/{incident['id']}"

    assert client.post(url + "/close", json={}).status_code == 422
    assert client.post(url + "/close", json={"reason": "   "}).status_code == 422
    closed = client.post(url + "/close", json={"reason": "Extinguido"})
    assert closed.status_code == 200
    assert closed.json()["closed_by"] == TEST_USER
    assert closed.json()["closure_reason"] == "Extinguido"
    assert closed.json()["closed_at"] is not None

    assert_error(client.post(url + "/close", json={"reason": "Otra vez"}), 409, "incident_closed")
    assert_error(client.post(url + "/verification", json={"status": "confirmed", "source": "Agente"}),
                 409, "incident_closed")

    reopened = client.post(url + "/reopen", json={"reason": "Se ha reavivado"})
    assert reopened.status_code == 200
    assert [reopened.json()[k] for k in ("closed_at", "closed_by", "closure_reason")] == [None, None, None]
    assert_error(client.post(url + "/reopen", json={"reason": "Otra vez"}), 409, "incident_open")


def test_list_hides_closed_by_default(client):
    first = create(client)
    second = create(client, municipality="Báguena", lat=41.03, lon=-1.34)
    client.post(f"/api/incidents/{first['id']}/close", json={"reason": "Extinguido"})

    assert [i["id"] for i in client.get("/api/incidents").json()] == [second["id"]]
    assert [i["id"] for i in client.get("/api/incidents?include_closed=true").json()] == [second["id"], first["id"]]


def test_missing_incident_is_404(client):
    assert_error(client.post("/api/incidents/999/close", json={"reason": "Extinguido"}), 404, "incident_not_found")


def test_code_grows_past_four_digits():
    incident = Incident(
        id=12345, event_type="fire", custom_type=None, municipality="Calamocha", description=None, lat=None,
        lon=None, origin="manual", created_by="op01", created_at="2026-12-17T10:00:00+00:00",
        verification_status="unverified", verification_source=None, verified_by=None, verified_at=None,
        closed_at=None, closed_by=None, closure_reason=None)

    assert incident.code == "INC-12345"


def test_every_action_is_audited(client, source):
    incident = create(client)
    url = f"/api/incidents/{incident['id']}"
    client.post(url + "/verification", json={"status": "confirmed", "source": "Agente en el lugar"})
    client.post(url + "/close", json={"reason": "Extinguido"})
    client.post(url + "/reopen", json={"reason": "Se ha reavivado"})

    rows = [row for row in source.audit if row["entity_type"] == "incident"]

    assert [row["action"] for row in rows] == [
        "incident.created", "incident.verified", "incident.closed", "incident.reopened"]
    assert all(row["actor"] == TEST_USER and row["entity_id"] == incident["id"] for row in rows)
    assert rows[1]["details"] == {"from": "unverified", "to": "confirmed", "source": "Agente en el lugar"}
    assert rows[2]["reason"] == "Extinguido"


def test_requires_session(source):
    app.dependency_overrides[get_source] = lambda: source
    try:
        assert TestClient(app).get("/api/incidents").status_code == 401
    finally:
        app.dependency_overrides.clear()
