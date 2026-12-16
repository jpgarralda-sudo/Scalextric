from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.data_source import CsvSource, get_source
from app.main import app

FILES = {
    "bases.csv": "name,municipality_code,lat,lon\nBase A,,40.0,-1.0\n",
    "vehicles.csv": "call_sign,type,min_crew,water_capacity_l,fuel_percent,base,status\n"
                    "SIM-1,Autobomba urbana,1,3500,100,Base A,available\n"
                    "SIM-2,Autobomba ligera,1,1500,100,Base A,on_scene\n",
    "personnel.csv": "call_sign,role,shift,base,vehicle,on_duty_since,status\n"
                     "SIM-P1,Bombero,A,Base A,SIM-1,,available\nSIM-P2,Bombero,A,Base A,SIM-2,,on_scene\n",
    "municipalities.csv": "ine_code,name,lat,lon\n",
}
YESTERDAY = str(date.today() - timedelta(days=1))
NEXT_YEAR = str(date.today() + timedelta(days=365))
BREAKDOWN = {"vehicle_id": 1, "kind": "breakdown", "notes": "Fuga en la bomba"}


@pytest.fixture
def admin(tmp_path):
    for name, text in FILES.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    source = CsvSource(tmp_path)
    source.add_user("admin", "clave-admin", is_admin=True)
    source.add_user("SIM-OP01", "clave-op01")
    app.dependency_overrides[get_source] = lambda: source
    client = TestClient(app)
    client.post("/api/auth/login", json={"username": "admin", "password": "clave-admin"})
    client.source = source
    yield client
    app.dependency_overrides.clear()


def code(response):
    return response.status_code, response.json()["detail"]["code"]


def blocked_by(client, vehicle_id=1):
    return next(v["blocked_by"] for v in client.get("/api/vehicles").json() if v["id"] == vehicle_id)


def test_operators_get_403(admin):
    operator = TestClient(app)
    operator.post("/api/auth/login", json={"username": "SIM-OP01", "password": "clave-op01"})
    assert code(operator.get("/api/admin/maintenance")) == (403, "forbidden")


def test_new_record_is_open_listed_and_audited(admin):
    response = admin.post("/api/admin/maintenance", json=BREAKDOWN)

    assert response.status_code == 201
    record = response.json()
    assert record["closed_at"] is None and record["opened_at"] and record["id"] == 1
    assert admin.get("/api/admin/maintenance").json() == [record]
    assert admin.source.audit[-1]["action"] == "maintenance.created"


@pytest.mark.parametrize("change,expected", [
    ({"vehicle_id": 9}, (422, "unknown_vehicle")),
    ({"kind": "repair"}, (422, "invalid_request")),
    ({"itv_expiry_date": "pronto"}, (422, "invalid_request")),
    ({"closed_at": None}, (422, "invalid_request")),
])
def test_create_rejects_bad_data(admin, change, expected):
    assert code(admin.post("/api/admin/maintenance", json={**BREAKDOWN, **change})) == expected


def test_open_breakdown_blocks_dispatch_until_closed(admin):
    assert blocked_by(admin) == []
    admin.post("/api/admin/maintenance", json=BREAKDOWN)

    assert blocked_by(admin) == ["breakdown"]
    assert code(admin.patch("/api/vehicles/1", json={"status": "en_route"})) == (409, "vehicle_blocked")

    closed = admin.patch("/api/admin/maintenance/1", json={"closed": True})
    assert closed.json()["closed_at"] and admin.source.audit[-1]["action"] == "maintenance.closed"
    assert blocked_by(admin) == []
    assert admin.patch("/api/vehicles/1", json={"status": "en_route"}).status_code == 200


def test_reopening_blocks_again(admin):
    admin.post("/api/admin/maintenance", json=BREAKDOWN)
    admin.patch("/api/admin/maintenance/1", json={"closed": True})

    admin.patch("/api/admin/maintenance/1", json={"closed": False})

    assert admin.source.audit[-1]["action"] == "maintenance.reopened"
    assert blocked_by(admin) == ["breakdown"]


def test_preventive_record_does_not_block(admin):
    admin.post("/api/admin/maintenance", json={**BREAKDOWN, "kind": "preventive"})

    assert blocked_by(admin) == []


def test_latest_itv_date_decides(admin):
    itv = {"vehicle_id": 1, "kind": "preventive", "notes": "ITV"}
    admin.post("/api/admin/maintenance", json={**itv, "itv_expiry_date": YESTERDAY})
    assert blocked_by(admin) == ["itv_expired"]
    assert code(admin.patch("/api/vehicles/1", json={"status": "en_route"})) == (409, "vehicle_blocked")

    admin.post("/api/admin/maintenance", json={**itv, "itv_expiry_date": NEXT_YEAR})  # passed it again
    assert blocked_by(admin) == []


def test_blocked_vehicle_on_an_emergency_can_still_come_back(admin):
    admin.post("/api/admin/maintenance", json={**BREAKDOWN, "vehicle_id": 2})

    assert admin.patch("/api/vehicles/2", json={"status": "returning"}).status_code == 200


def test_edit_logs_changed_fields(admin):
    admin.post("/api/admin/maintenance", json=BREAKDOWN)

    admin.patch("/api/admin/maintenance/1", json={"notes": "Bomba cambiada", "itv_expiry_date": NEXT_YEAR})

    assert admin.source.audit[-1]["details"] == {"notes": "Bomba cambiada", "itv_expiry_date": NEXT_YEAR}


def test_unknown_record_is_404(admin):
    assert code(admin.patch("/api/admin/maintenance/9", json={"notes": "x"})) == (404, "maintenance_not_found")


@pytest.mark.parametrize("status", ["en_route", "on_scene"])
def test_blocked_vehicle_cannot_go_out_by_any_status(admin, status):
    admin.post("/api/admin/maintenance", json=BREAKDOWN)

    assert code(admin.patch("/api/vehicles/1", json={"status": status})) == (409, "vehicle_blocked")
