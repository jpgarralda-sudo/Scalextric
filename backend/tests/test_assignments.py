"""Deployed resources (T35): vehicles sent to an incident."""

import pytest

from app.data_source import CsvSource
from app.main import app
from tests.conftest import TEST_USER, logged_in_client

MUNICIPALITIES = "ine_code,name,lat,lon\n44050,Calamocha,40.9139,-1.2952\n"
BASES = "name,municipality_code,lat,lon\nBase A,44050,40.9,-1.3\n"
VEHICLES = ("call_sign,type,min_crew,water_capacity_l,fuel_percent,base,status\n"
            "BRP-1,Autobomba,1,3000,80,Base A,available\n"
            "BRP-2,Autobomba,1,3000,80,Base A,available\n"
            "BRP-3,Autobomba,2,3000,80,Base A,available\n")
PERSONNEL = ("call_sign,role,shift,base,vehicle,on_duty_since,status\n"
             "P-1,Bombero,A,Base A,BRP-1,,available\n"
             "P-2,Bombero,A,Base A,BRP-2,,available\n")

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


@pytest.fixture
def incident(client):
    return client.post("/api/incidents", json=FIRE).json()["id"]


def send(client, incident_id, vehicle_id):
    return client.post(f"/api/incidents/{incident_id}/assignments", json={"vehicle_id": vehicle_id})


def assert_error(response, status_code, code):
    assert response.status_code == status_code, response.json()
    detail = response.json()["detail"]
    assert detail["code"] == code and detail["message"]


def status_of(client, vehicle_id):
    return next(v["status"] for v in client.get("/api/vehicles").json() if v["id"] == vehicle_id)


def active(client):
    return client.get("/api/assignments?active=true").json()


def test_send_assigns_and_sets_the_vehicle_en_route(client, source, incident):
    response = send(client, incident, 1)

    assert response.status_code == 201, response.json()
    body = response.json()
    assert (body["incident_id"], body["vehicle_id"], body["assigned_by"]) == (incident, 1, TEST_USER)
    assert body["released_at"] is None
    assert status_of(client, 1) == "en_route"
    assert active(client) == [body]
    assert "assignment.created" in [row["action"] for row in source.audit]


def test_send_is_refused(client, incident):
    assert_error(send(client, 99, 1), 404, "incident_not_found")
    assert_error(send(client, incident, 99), 404, "vehicle_not_found")
    assert_error(send(client, incident, 3), 409, "crew_incomplete")

    send(client, incident, 1)
    assert_error(send(client, incident, 1), 409, "vehicle_assigned")

    client.patch("/api/vehicles/2", json={"status": "out_of_service"})
    assert_error(send(client, incident, 2), 409, "vehicle_not_available")
    assert len(active(client)) == 1


def test_no_vehicle_goes_to_a_closed_or_dismissed_incident(client, incident):
    client.post(f"/api/incidents/{incident}/verification", json={"status": "dismissed", "reason": "Falsa alarma"})
    assert_error(send(client, incident, 1), 409, "incident_dismissed")

    client.post(f"/api/incidents/{incident}/close", json={"reason": "Fin"})
    assert_error(send(client, incident, 1), 409, "incident_closed")
    assert status_of(client, 1) == "available"


def test_release_frees_the_vehicle(client, incident):
    assignment = send(client, incident, 1).json()

    released = client.post(f"/api/assignments/{assignment['id']}/release")

    assert released.status_code == 200 and released.json()["released_at"]
    assert status_of(client, 1) == "available"
    assert active(client) == []
    assert len(client.get("/api/assignments").json()) == 1  # history is kept
    assert_error(client.post(f"/api/assignments/{assignment['id']}/release"), 409, "already_released")
    assert_error(client.post("/api/assignments/99/release"), 404, "assignment_not_found")


@pytest.mark.parametrize("status,still_assigned", [
    ("on_scene", True), ("returning", True), ("available", False), ("out_of_service", False)])
def test_status_change_releases_only_back_at_base(client, incident, status, still_assigned):
    send(client, incident, 1)

    client.patch("/api/vehicles/1", json={"status": status})

    assert bool(active(client)) == still_assigned


def test_closing_an_incident_releases_its_vehicles_only(client, source, incident):
    other = client.post("/api/incidents", json=FIRE).json()["id"]
    send(client, incident, 1)
    send(client, other, 2)

    assert client.post(f"/api/incidents/{incident}/close", json={"reason": "Fin"}).status_code == 200

    assert [a["vehicle_id"] for a in active(client)] == [2]
    assert (status_of(client, 1), status_of(client, 2)) == ("available", "en_route")
    assert "assignment.released" in [row["action"] for row in source.audit]
