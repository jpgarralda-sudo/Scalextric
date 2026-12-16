import pytest
from fastapi.testclient import TestClient

from app import data_source
from app.data_source import CsvSource, get_source
from app.main import app
from tests.conftest import logged_in_client

BASES = "name,municipality_code,lat,lon\nBase A,,40.0,-1.0\nBase B,44050,40.9,-1.3\n"
VEHICLES = (
    "call_sign,type,min_crew,water_capacity_l,fuel_percent,base,status\n"
    "SIM-1,Autobomba urbana,2,3500,100,Base A,available\n"
    "SIM-2,Vehículo de mando,1,0,80,Base B,out_of_service\n"
)
PERSONNEL = (
    "call_sign,role,shift,base,vehicle,on_duty_since,status\n"
    "SIM-P01,Bombero,A,Base A,SIM-1,,available\n"
    "SIM-P02,Bombero,A,Base A,SIM-1,,available\n"
    "SIM-P03,Mando,A,Base B,,,available\n"
)


@pytest.fixture
def client(tmp_path):
    """API on small fictitious CSV files; no database and no real data needed."""
    for name, text in (("bases.csv", BASES), ("vehicles.csv", VEHICLES), ("personnel.csv", PERSONNEL)):
        (tmp_path / name).write_text(text, encoding="utf-8")
    yield logged_in_client(CsvSource(tmp_path))
    app.dependency_overrides.clear()


def assert_error(response, status_code, code):
    assert response.status_code == status_code
    detail = response.json()["detail"]
    assert detail["code"] == code and detail["message"]


def test_list_returns_all_vehicles_with_schema_fields(client):
    response = client.get("/api/vehicles")

    assert response.status_code == 200
    assert response.json() == [
        {"id": 1, "call_sign": "SIM-1", "type": "Autobomba urbana", "status": "available",
         "base_id": 1, "min_crew": 2, "crew_count": 2, "water_capacity_l": 3500, "fuel_percent": 100, "blocked_by": []},
        {"id": 2, "call_sign": "SIM-2", "type": "Vehículo de mando", "status": "out_of_service",
         "base_id": 2, "min_crew": 1, "crew_count": 0, "water_capacity_l": 0, "fuel_percent": 80, "blocked_by": []},
    ]


def test_filter_by_status(client):
    response = client.get("/api/vehicles", params={"status": "out_of_service"})

    assert [v["call_sign"] for v in response.json()] == ["SIM-2"]


def test_unknown_status_filter_is_422(client):
    assert_error(client.get("/api/vehicles", params={"status": "broken"}), 422, "invalid_request")


def test_change_status_updates_and_is_kept(client):
    response = client.patch("/api/vehicles/1", json={"status": "en_route",
                                                     "reason": "Salida a incendio"})

    assert response.status_code == 200
    assert response.json()["status"] == "en_route"
    assert client.get("/api/vehicles", params={"status": "en_route"}).json()[0]["id"] == 1


def test_reason_is_optional(client):
    response = client.patch("/api/vehicles/2", json={"status": "available"})

    assert response.status_code == 200


def test_unknown_vehicle_is_404(client):
    assert_error(client.patch("/api/vehicles/99", json={"status": "available"}),
                 404, "vehicle_not_found")


@pytest.mark.parametrize("body", [
    {"status": "broken"},                       # not a schema status
    {},                                         # status missing
    {"status": "available", "actor": "OP-01"},  # the author comes from the session
    {"status": "available", "x": 1},            # unknown field
])
def test_bad_body_is_422(client, body):
    assert_error(client.patch("/api/vehicles/1", json=body), 422, "invalid_request")


def test_non_numeric_id_is_422(client):
    assert_error(client.patch("/api/vehicles/abc", json={"status": "available"}),
                 422, "invalid_request")


def test_real_data_files_load():
    vehicles = {v["call_sign"]: v for v in CsvSource().list_vehicles()}

    assert len(vehicles) == 12
    assert (vehicles["SIM-CA-BUP"]["id"], vehicles["SIM-CA-BUP"]["base_id"],
            vehicles["SIM-CA-BUP"]["crew_count"]) == (7, 2, 3)


def test_cors_allows_the_dev_web(client):
    response = client.get("/api/vehicles", headers={"Origin": "http://localhost:5173"})

    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_data_source_defaults_to_csv_and_rejects_unknown(monkeypatch, tmp_path):
    monkeypatch.setattr(data_source, "ENV_FILE", tmp_path / ".env")  # never read the real .env
    monkeypatch.delenv("DATA_SOURCE", raising=False)
    get_source.cache_clear()
    assert isinstance(get_source(), CsvSource)

    monkeypatch.setenv("DATA_SOURCE", "excel")
    get_source.cache_clear()
    with pytest.raises(RuntimeError, match="DATA_SOURCE"):
        get_source()
    get_source.cache_clear()


@pytest.mark.parametrize("status", ["en_route", "on_scene"])
def test_incomplete_crew_cannot_go_out(client, status):
    # SIM-2 needs 1 person and has none
    assert_error(client.patch("/api/vehicles/2", json={"status": status}), 409, "crew_incomplete")


def test_incomplete_crew_can_still_change_to_other_statuses(client):
    assert client.patch("/api/vehicles/2", json={"status": "available"}).status_code == 200
