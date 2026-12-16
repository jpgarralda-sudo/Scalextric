import pytest
from fastapi.testclient import TestClient

from app.data_source import CsvSource, get_source
from app.main import app
from tests.conftest import TEST_PASSWORD, TEST_USER, logged_in_client

FILES = {
    "bases.csv": "name,municipality_code,lat,lon\nBase A,,40.0,-1.0\n",
    "vehicles.csv": "call_sign,type,min_crew,water_capacity_l,fuel_percent,base,status\n"
                    "SIM-1,Autobomba urbana,1,0,100,Base A,available\n",
    "personnel.csv": "call_sign,role,shift,base,vehicle,on_duty_since,status\nSIM-P1,Bombero,A,Base A,SIM-1,,available\n",
    "municipalities.csv": "ine_code,name,lat,lon\n44050,Calamocha,40.9,-1.3\n",
}


@pytest.fixture
def source(tmp_path):
    for name, text in FILES.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    yield CsvSource(tmp_path)
    app.dependency_overrides.clear()


@pytest.fixture
def client(source):
    client = logged_in_client(source)
    source.audit.clear()  # keep only what each test does
    return client


def test_status_change_is_logged_with_session_user(client, source):
    client.patch("/api/vehicles/1", json={"status": "out_of_service", "reason": "Fallo de la bomba"})

    [entry] = source.audit
    assert entry.pop("occurred_at")
    assert entry == {"actor": TEST_USER, "action": "vehicle.status_changed", "entity_type": "vehicle",
                     "entity_id": 1, "reason": "Fallo de la bomba",
                     "details": {"from": "available", "to": "out_of_service"}}


def test_dispatch_logs_the_municipality(client, source):
    response = client.patch("/api/vehicles/1", json={"status": "en_route", "municipality_code": "44050"})

    assert response.status_code == 200
    assert source.audit[0]["details"] == {"from": "available", "to": "en_route", "municipality_code": "44050"}
    assert source.audit[0]["reason"] is None


def test_unknown_municipality_changes_nothing(client, source):
    response = client.patch("/api/vehicles/1", json={"status": "en_route", "municipality_code": "99999"})

    assert response.status_code == 422 and response.json()["detail"]["code"] == "unknown_municipality"
    assert source.list_vehicles()[0]["status"] == "available"
    assert source.audit == []


def test_unknown_vehicle_logs_nothing(client, source):
    assert client.patch("/api/vehicles/99", json={"status": "available"}).status_code == 404
    assert source.audit == []


def test_login_failed_login_and_logout_are_logged(source):
    app.dependency_overrides[get_source] = lambda: source
    source.add_user(TEST_USER, TEST_PASSWORD)
    client = TestClient(app)

    client.post("/api/auth/login", json={"username": "NADIE", "password": "x"})
    client.post("/api/auth/login", json={"username": TEST_USER, "password": TEST_PASSWORD})
    client.post("/api/auth/logout")

    assert [(e["actor"], e["action"], e["entity_id"]) for e in source.audit] == [
        ("NADIE", "auth.login_failed", None),
        (TEST_USER, "auth.login", 1),
        (TEST_USER, "auth.logout", 1),
    ]


def test_nothing_is_logged_without_a_session(source):
    app.dependency_overrides[get_source] = lambda: source
    TestClient(app).patch("/api/vehicles/1", json={"status": "en_route"})
    TestClient(app).post("/api/auth/logout")

    assert source.audit == []


@pytest.mark.parametrize("body", [
    {"status": "en_route", "reason": "x" * 501},
    {"status": "en_route", "municipality_code": "4" * 6},
])
def test_overlong_reason_or_code_is_422_and_not_logged(client, source, body):
    assert client.patch("/api/vehicles/1", json=body).status_code == 422
    assert source.audit == []
