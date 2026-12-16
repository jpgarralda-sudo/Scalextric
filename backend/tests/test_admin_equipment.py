import pytest
from fastapi.testclient import TestClient

from app.data_source import CsvSource, get_source
from app.main import app

FILES = {
    "bases.csv": "name,municipality_code,lat,lon\n",
    "vehicles.csv": "call_sign,type,min_crew,water_capacity_l,fuel_percent,base,status\n",
    "personnel.csv": "call_sign,role,shift,base,vehicle,on_duty_since,status\n",
    "municipalities.csv": "ine_code,name,lat,lon\n",
}
HOSES = {"type": "Manguera 25 mm", "total_quantity": 40, "min_recommended": 15,
         "location": "Parque de bomberos de Calamocha", "check_due_date": "2027-03-01"}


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
    assert client.post("/api/admin/equipment", json=HOSES).status_code == 201
    yield client
    app.dependency_overrides.clear()


def code(response):
    return response.status_code, response.json()["detail"]["code"]


def lend(admin, units):
    """Units out on an emergency (movements are an operator feature, not built yet)."""
    admin.source._equipment[1]["available_quantity"] -= units


def test_operators_get_403(admin):
    operator = TestClient(app)
    operator.post("/api/auth/login", json={"username": "SIM-OP01", "password": "clave-op01"})
    assert code(operator.get("/api/admin/equipment")) == (403, "forbidden")


def test_new_equipment_starts_all_available_and_is_audited(admin):
    assert admin.get("/api/admin/equipment").json() == [
        {**HOSES, "id": 1, "available_quantity": 40, "below_minimum": False, "retired_at": None}]
    assert admin.source.audit[-1]["action"] == "equipment.created"


@pytest.mark.parametrize("change", [
    {"total_quantity": -1}, {"min_recommended": -1}, {"type": ""}, {"location": ""},
    {"check_due_date": "mañana"}, {"available_quantity": 3},
])
def test_create_rejects_bad_data(admin, change):
    assert code(admin.post("/api/admin/equipment", json={**HOSES, **change})) == (422, "invalid_request")


def test_without_check_date_is_fine(admin):
    body = {k: v for k, v in HOSES.items() if k != "check_due_date"}
    assert admin.post("/api/admin/equipment", json=body).json()["check_due_date"] is None


def test_changing_the_total_moves_the_available_units_too(admin):
    lend(admin, 30)  # 10 left

    response = admin.patch("/api/admin/equipment/1", json={"total_quantity": 35})

    assert (response.json()["total_quantity"], response.json()["available_quantity"]) == (35, 5)
    assert response.json()["below_minimum"] is True
    assert admin.source.audit[-1]["details"] == {"total_quantity": 35}


def test_total_cannot_drop_below_the_units_out(admin):
    lend(admin, 30)

    assert code(admin.patch("/api/admin/equipment/1", json={"total_quantity": 29})) == (409, "equipment_in_use")


def test_retire_needs_every_unit_back(admin):
    lend(admin, 1)
    assert code(admin.patch("/api/admin/equipment/1", json={"retired": True})) == (409, "equipment_in_use")
    lend(admin, -1)

    response = admin.patch("/api/admin/equipment/1", json={"retired": True})
    assert response.status_code == 200 and response.json()["retired_at"]
    assert admin.source.audit[-1]["action"] == "equipment.retired"


def test_check_date_can_be_cleared(admin):
    assert admin.patch("/api/admin/equipment/1", json={"check_due_date": None}).json()["check_due_date"] is None


def test_unknown_equipment_is_404(admin):
    assert code(admin.patch("/api/admin/equipment/9", json={"type": "X"})) == (404, "equipment_not_found")


def test_date_change_is_logged_as_text(admin):
    admin.patch("/api/admin/equipment/1", json={"check_due_date": "2027-06-30"})

    assert admin.source.audit[-1]["details"] == {"check_due_date": "2027-06-30"}
