import pytest
from fastapi.testclient import TestClient

from app.data_source import CsvSource, get_source
from app.main import app

FILES = {
    "bases.csv": "name,municipality_code,lat,lon\nBase A,,40.0,-1.0\nBase B,,40.9,-1.3\n",
    "vehicles.csv": "call_sign,type,min_crew,water_capacity_l,fuel_percent,base,status\n"
                    "SIM-1,Autobomba urbana,2,3500,100,Base A,available\n"
                    "SIM-2,Vehículo de mando,1,0,80,Base B,on_scene\n",
    "personnel.csv": "call_sign,role,shift,base,vehicle,on_duty_since,status\n"
                     "SIM-P1,Bombero,A,Base A,SIM-1,,available\n"
                     "SIM-P2,Mando,A,Base B,SIM-2,,on_scene\n",
    "municipalities.csv": "ine_code,name,lat,lon\n",
}
NEW = {"call_sign": "SIM-P3", "role": "Bombero", "shift": "B", "base_id": 1, "vehicle_id": 1}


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


def crew(client, vehicle_id):
    return next(v["crew_count"] for v in client.get("/api/admin/vehicles").json() if v["id"] == vehicle_id)


def test_operators_get_403(admin):
    operator = TestClient(app)
    operator.post("/api/auth/login", json={"username": "SIM-OP01", "password": "clave-op01"})
    assert code(operator.get("/api/admin/personnel")) == (403, "forbidden")


def test_list_includes_both_people(admin):
    people = admin.get("/api/admin/personnel").json()
    assert [(p["call_sign"], p["base_id"], p["vehicle_id"], p["status"]) for p in people] == [
        ("SIM-P1", 1, 1, "available"), ("SIM-P2", 2, 2, "on_scene")]


def test_new_person_joins_the_crew_and_is_audited(admin):
    response = admin.post("/api/admin/personnel", json=NEW)

    assert response.status_code == 201
    assert response.json() == {**NEW, "id": 3, "status": "available", "retired_at": None}
    assert crew(admin, 1) == 2
    assert admin.source.audit[-1]["action"] == "personnel.created"


@pytest.mark.parametrize("change,expected", [
    ({"call_sign": "SIM-P1"}, (409, "call_sign_taken")),
    ({"base_id": 9}, (422, "unknown_base")),
    ({"vehicle_id": 9}, (422, "unknown_vehicle")),
    ({"vehicle_id": 2}, (422, "vehicle_not_in_base")),  # SIM-2 belongs to Base B
    ({"role": ""}, (422, "invalid_request")),
    ({"status": "on_scene"}, (422, "invalid_request")),
])
def test_create_rejects_bad_data(admin, change, expected):
    assert code(admin.post("/api/admin/personnel", json={**NEW, **change})) == expected


def test_without_vehicle_is_fine(admin):
    body = {k: v for k, v in NEW.items() if k != "vehicle_id"}
    assert admin.post("/api/admin/personnel", json=body).json()["vehicle_id"] is None


def test_person_on_an_emergency_can_be_retired_and_leaves_the_crew(admin):
    response = admin.patch("/api/admin/personnel/2", json={"retired": True})

    assert response.status_code == 200 and response.json()["retired_at"]
    assert response.json()["vehicle_id"] == 2  # kept for the history
    assert crew(admin, 2) == 0
    assert admin.source.audit[-1]["action"] == "personnel.retired"


def test_restore_needs_base_and_vehicle_in_use(admin):
    admin.patch("/api/admin/personnel/1", json={"retired": True})
    admin.patch("/api/admin/vehicles/1", json={"retired": True})

    assert code(admin.patch("/api/admin/personnel/1", json={"retired": False})) == (409, "vehicle_retired")
    restored = admin.patch("/api/admin/personnel/1", json={"retired": False, "vehicle_id": None})
    assert restored.status_code == 200 and restored.json()["vehicle_id"] is None
    assert admin.source.audit[-1]["action"] == "personnel.restored"


def test_moving_to_another_vehicle_updates_both_crews(admin):
    response = admin.patch("/api/admin/personnel/1", json={"base_id": 2, "vehicle_id": 2})

    assert response.status_code == 200
    assert (crew(admin, 1), crew(admin, 2)) == (0, 2)
    assert admin.source.audit[-1]["details"] == {"base_id": 2, "vehicle_id": 2}


def test_base_with_personnel_cannot_be_retired(admin):
    admin.patch("/api/admin/vehicles/1", json={"retired": True})

    assert code(admin.patch("/api/admin/bases/1", json={"retired": True})) == (409, "base_has_personnel")


def test_unknown_person_is_404(admin):
    assert code(admin.patch("/api/admin/personnel/99", json={"shift": "C"})) == (404, "personnel_not_found")
