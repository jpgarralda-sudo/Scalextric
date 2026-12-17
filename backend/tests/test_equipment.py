import pytest

from app.data_source import CsvSource
from app.main import app
from tests.conftest import TEST_USER, logged_in_client

BASES = "name,municipality_code,lat,lon\nBase A,,40.0,-1.0\n"
VEHICLES = "call_sign,type,min_crew,water_capacity_l,fuel_percent,base,status\n"
PERSONNEL = "call_sign,role,shift,base,vehicle,on_duty_since,status\n"


@pytest.fixture
def source(tmp_path):
    """Fictitious data: one item with 40 units and a minimum of 15; one retired item."""
    for name, text in (("bases.csv", BASES), ("vehicles.csv", VEHICLES), ("personnel.csv", PERSONNEL)):
        (tmp_path / name).write_text(text, encoding="utf-8")
    source = CsvSource(tmp_path)
    source.create_equipment({"type": "Manguera 25 mm", "total_quantity": 40,
                             "min_recommended": 15, "location": "Base A"}, "SIM-ADMIN")
    source.create_equipment({"type": "Batefuegos", "total_quantity": 5,
                             "min_recommended": 0, "location": "Base A"}, "SIM-ADMIN")
    source.update_equipment(2, {"retired": True}, "SIM-ADMIN")
    return source


@pytest.fixture
def client(source):
    yield logged_in_client(source)
    app.dependency_overrides.clear()


def move(client, quantity, item_id=1, **extra):
    return client.post(f"/api/equipment/{item_id}/movements", json={"quantity": quantity, **extra})


def assert_error(response, status_code, code):
    assert response.status_code == status_code
    detail = response.json()["detail"]
    assert detail["code"] == code and detail["message"]


def test_list_returns_items_in_use_with_contract_fields(client):
    response = client.get("/api/equipment")

    assert response.status_code == 200
    assert response.json() == [
        {"id": 1, "type": "Manguera 25 mm", "total_quantity": 40, "available_quantity": 40,
         "min_recommended": 15, "below_minimum": False, "location": "Base A", "check_due_date": None},
    ]


def test_withdrawal_below_minimum_raises_the_flag(client):
    response = move(client, -26, reason="Salida a incendio")

    assert response.status_code == 200
    assert response.json()["available_quantity"] == 14
    assert response.json()["below_minimum"] is True
    assert client.get("/api/equipment").json()[0]["available_quantity"] == 14


def test_reaching_exactly_the_minimum_does_not_raise_the_flag(client):
    assert move(client, -25).json()["below_minimum"] is False


def test_return_adds_units_back(client):
    move(client, -10)

    response = move(client, 4)

    assert response.json()["available_quantity"] == 34
    assert response.json()["total_quantity"] == 40


def test_withdrawing_more_than_available_is_rejected(client):
    assert_error(move(client, -41), 409, "insufficient_stock")
    assert client.get("/api/equipment").json()[0]["available_quantity"] == 40


def test_returning_above_the_total_is_rejected(client):
    assert_error(move(client, 1), 409, "exceeds_total")


@pytest.mark.parametrize("quantity", [0, 1.5, "tres", None])
def test_invalid_quantity_is_422(client, quantity):
    assert_error(move(client, quantity), 422, "invalid_request")


def test_actor_cannot_be_sent_by_the_screen(client):
    assert_error(move(client, -1, actor="SIM-OTHER"), 422, "invalid_request")


def test_unknown_item_is_404(client):
    assert_error(move(client, -1, item_id=99), 404, "equipment_not_found")


def test_retired_item_cannot_move(client):
    assert_error(move(client, -1, item_id=2), 409, "equipment_retired")


def test_movement_is_audited_with_session_user_and_reason(client, source):
    move(client, -3, reason="Salida a incendio")

    entry = source.audit[-1]
    assert (entry["actor"], entry["action"], entry["entity_type"], entry["entity_id"]) == (
        TEST_USER, "equipment.movement", "equipment", 1)
    assert entry["reason"] == "Salida a incendio"
    assert entry["details"] == {"quantity": -3, "from": 40, "to": 37}


@pytest.mark.parametrize("method, path", [("get", "/api/equipment"), ("post", "/api/equipment/1/movements")])
def test_routes_need_a_session(client, method, path):
    client.cookies.clear()

    assert_error(client.request(method, path, json={"quantity": -1}), 401, "not_authenticated")
