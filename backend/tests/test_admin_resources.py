import pytest
from fastapi.testclient import TestClient

from app.data_source import CsvSource, get_source
from app.main import app

FILES = {
    "bases.csv": "name,municipality_code,lat,lon\nBase A,,40.0,-1.0\nBase B,44050,40.9,-1.3\nBase vacía,,40.5,-1.1\n",
    "vehicles.csv": "call_sign,type,min_crew,water_capacity_l,fuel_percent,base,status\n"
                    "SIM-1,Autobomba urbana,2,3500,100,Base A,available\n"
                    "SIM-2,Vehículo de mando,1,0,80,Base B,en_route\n",
    "personnel.csv": "call_sign,role,shift,base,vehicle,on_duty_since,status\n",
    "municipalities.csv": "ine_code,name,lat,lon\n44050,Calamocha,40.9,-1.3\n",
}
NEW_BASE = {"name": "Base nueva", "municipality_code": "44050", "lat": 40.95, "lon": -1.25}
NEW_VEHICLE = {"call_sign": "SIM-3", "type": "Autobomba ligera", "min_crew": 2,
               "water_capacity_l": 1500, "fuel_percent": 90, "base_id": 1}


@pytest.fixture
def source(tmp_path):
    for name, text in FILES.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    source = CsvSource(tmp_path)
    source.add_user("admin", "clave-admin", is_admin=True)
    source.add_user("SIM-OP01", "clave-op01")
    app.dependency_overrides[get_source] = lambda: source
    yield source
    app.dependency_overrides.clear()


def client_as(username, password):
    client = TestClient(app)
    assert client.post("/api/auth/login", json={"username": username, "password": password}).status_code == 200
    return client


@pytest.fixture
def admin(source):
    client = client_as("admin", "clave-admin")
    source.audit.clear()
    return client


def code(response):
    return response.status_code, response.json()["detail"]["code"]


@pytest.mark.parametrize("path", ["/api/admin/bases", "/api/admin/vehicles"])
def test_operators_get_403(source, path):
    assert code(client_as("SIM-OP01", "clave-op01").get(path)) == (403, "forbidden")


def test_create_base_is_listed_and_audited(admin, source):
    response = admin.post("/api/admin/bases", json=NEW_BASE)

    assert response.status_code == 201
    assert response.json() == {**NEW_BASE, "id": 4, "retired_at": None}
    assert [b["name"] for b in admin.get("/api/bases").json()][-1] == "Base nueva"
    assert (source.audit[-1]["action"], source.audit[-1]["entity_id"]) == ("base.created", 4)


@pytest.mark.parametrize("change,expected", [
    ({"name": "Base A"}, (409, "name_taken")),
    ({"municipality_code": "99999"}, (422, "unknown_municipality")),
    ({"lat": 91}, (422, "invalid_request")),
])
def test_create_base_rejects_bad_data(admin, change, expected):
    assert code(admin.post("/api/admin/bases", json={**NEW_BASE, **change})) == expected


def test_retire_base_hides_it_but_keeps_it_for_admins(admin, source):
    response = admin.patch("/api/admin/bases/3", json={"retired": True})

    assert response.status_code == 200 and response.json()["retired_at"]
    assert "Base vacía" not in [b["name"] for b in admin.get("/api/bases").json()]
    assert "Base vacía" in [b["name"] for b in admin.get("/api/admin/bases").json()]
    assert source.audit[-1]["action"] == "base.retired"
    admin.patch("/api/admin/bases/3", json={"retired": False})
    assert source.audit[-1]["action"] == "base.restored"


def test_base_with_vehicles_cannot_be_retired(admin):
    assert code(admin.patch("/api/admin/bases/1", json={"retired": True})) == (409, "base_has_vehicles")


def test_edit_base_logs_changed_fields(admin, source):
    admin.patch("/api/admin/bases/1", json={"name": "Base A", "lat": 40.1})

    assert source.audit[-1]["details"] == {"lat": 40.1}


def test_create_vehicle_shows_in_inventory_and_is_audited(admin, source):
    response = admin.post("/api/admin/vehicles", json=NEW_VEHICLE)

    assert response.status_code == 201
    created = response.json()
    assert created["status"] == "available" and created["crew_count"] == 0 and created["retired_at"] is None
    assert "SIM-3" in [v["call_sign"] for v in admin.get("/api/vehicles").json()]
    assert source.audit[-1]["action"] == "vehicle.created"


@pytest.mark.parametrize("change,expected", [
    ({"call_sign": "SIM-1"}, (409, "call_sign_taken")),
    ({"base_id": 99}, (422, "unknown_base")),
    ({"min_crew": 0}, (422, "invalid_request")),
    ({"fuel_percent": 101}, (422, "invalid_request")),
])
def test_create_vehicle_rejects_bad_data(admin, change, expected):
    assert code(admin.post("/api/admin/vehicles", json={**NEW_VEHICLE, **change})) == expected


def test_vehicle_cannot_go_to_a_retired_base(admin):
    admin.patch("/api/admin/bases/3", json={"retired": True})

    assert code(admin.post("/api/admin/vehicles", json={**NEW_VEHICLE, "base_id": 3})) == (422, "unknown_base")


def test_retired_vehicle_leaves_inventory_and_cannot_change_status(admin, source):
    assert admin.patch("/api/admin/vehicles/1", json={"retired": True}).status_code == 200
    assert "SIM-1" not in [v["call_sign"] for v in admin.get("/api/vehicles").json()]
    assert code(admin.patch("/api/vehicles/1", json={"status": "en_route"})) == (409, "vehicle_retired")
    assert source.audit[-1]["action"] == "vehicle.retired"


def test_busy_vehicle_cannot_be_retired(admin):
    assert code(admin.patch("/api/admin/vehicles/2", json={"retired": True})) == (409, "vehicle_busy")


def test_unknown_ids_are_404(admin):
    assert code(admin.patch("/api/admin/bases/99", json={"name": "X"})) == (404, "base_not_found")
    assert code(admin.patch("/api/admin/vehicles/99", json={"type": "X"})) == (404, "vehicle_not_found")


@pytest.mark.parametrize("path,body", [
    ("/api/admin/vehicles/1", {"status": "on_scene"}),  # status changes go through /api/vehicles
    ("/api/admin/vehicles/1", {"id": 5}),
    ("/api/admin/bases/1", {"retired_at": None}),
])
def test_unknown_fields_are_422(admin, path, body):
    assert code(admin.patch(path, json=body)) == (422, "invalid_request")


def test_vehicle_cannot_be_restored_into_a_retired_base(admin):
    admin.patch("/api/admin/vehicles/1", json={"retired": True})
    admin.patch("/api/admin/bases/1", json={"retired": True})

    assert code(admin.patch("/api/admin/vehicles/1", json={"retired": False})) == (409, "base_retired")
    # Moving it to a base in use at the same time is fine
    assert admin.patch("/api/admin/vehicles/1", json={"retired": False, "base_id": 2}).status_code == 200


def test_municipality_can_be_cleared(admin, source):
    response = admin.patch("/api/admin/bases/2", json={"municipality_code": None})

    assert response.json()["municipality_code"] is None
    assert source.audit[-1]["details"] == {"municipality_code": None}


def test_empty_municipality_is_422(admin):
    assert code(admin.post("/api/admin/bases", json={**NEW_BASE, "municipality_code": ""})) == (422, "invalid_request")


def test_reason_is_optional_and_kept_in_the_audit(admin, source):
    admin.post("/api/admin/bases", json={**NEW_BASE, "reason": "Nueva base de verano"})
    assert source.audit[-1]["reason"] == "Nueva base de verano"

    admin.patch("/api/admin/vehicles/1", json={"retired": True, "fuel_percent": 10, "reason": "Fin de vida útil"})
    assert [(e["action"], e["reason"]) for e in source.audit[-2:]] == [
        ("vehicle.updated", "Fin de vida útil"), ("vehicle.retired", "Fin de vida útil")]

    admin.patch("/api/admin/bases/3", json={"retired": True})
    assert source.audit[-1]["reason"] is None


def test_overlong_reason_is_422(admin):
    assert code(admin.patch("/api/admin/bases/1", json={"reason": "x" * 501})) == (422, "invalid_request")
