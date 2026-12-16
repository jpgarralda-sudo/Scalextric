import pytest
from fastapi.testclient import TestClient

from app.data_source import CsvSource, get_source
from app.main import app

FILES = {
    "bases.csv": "name,municipality_code,lat,lon\nBase A,,40.0,-1.0\n",
    "vehicles.csv": "call_sign,type,min_crew,water_capacity_l,fuel_percent,base,status\n",
    "personnel.csv": "call_sign,vehicle\n",
}
NEW = {"username": "SIM-OP05", "first_name": "Operadora", "last_name": "Cinco",
       "email": "sim-op05@example.com", "is_admin": False, "active": True, "password": "clave-larga"}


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
    return client_as("admin", "clave-admin")


def code(response):
    return response.status_code, response.json()["detail"]["code"]


@pytest.mark.parametrize("method,path", [
    ("get", "/api/admin/users"), ("post", "/api/admin/users"), ("patch", "/api/admin/users/1"),
    ("put", "/api/admin/users/1/password"), ("get", "/api/admin/audit"),
])
def test_operators_get_403(source, method, path):
    response = getattr(client_as("SIM-OP01", "clave-op01"), method)(path, **({} if method == "get" else {"json": {}}))

    assert code(response) == (403, "forbidden")


def test_without_session_is_401(source):
    assert TestClient(app).get("/api/admin/users").status_code == 401


def test_list_users_never_shows_hashes(admin):
    users = admin.get("/api/admin/users").json()

    assert [u["username"] for u in users] == ["admin", "SIM-OP01"]
    assert set(users[0]) == {"id", "username", "first_name", "last_name", "email", "is_admin", "active"}


def test_create_user_can_log_in_and_is_audited(admin, source):
    response = admin.post("/api/admin/users", json=NEW)

    assert response.status_code == 201 and response.json()["username"] == "SIM-OP05"
    client_as("SIM-OP05", "clave-larga")
    entry = next(e for e in source.audit if e["action"] == "user.created")
    assert (entry["actor"], entry["entity_id"]) == ("admin", response.json()["id"])
    assert "clave-larga" not in str(source.audit)


@pytest.mark.parametrize("change,expected", [
    ({"password": "corta"}, (422, "invalid_request")),
    ({"email": "alguien@gmail.com"}, (422, "invalid_email")),
    ({"username": "SIM-OP01"}, (409, "username_taken")),
    ({"email": "sim-op01@example.com"}, (409, "email_taken")),
])
def test_create_rejects_bad_data(admin, source, change, expected):
    source.find_user("SIM-OP01")["email"] = "sim-op01@example.com"

    assert code(admin.post("/api/admin/users", json={**NEW, **change})) == expected


def test_deactivating_a_user_cuts_their_session(admin, source):
    operator = client_as("SIM-OP01", "clave-op01")
    response = admin.patch("/api/admin/users/2", json={"active": False})

    assert response.status_code == 200 and response.json()["active"] is False
    assert operator.get("/api/auth/me").status_code == 401
    entry = source.audit[-1]
    assert (entry["action"], entry["details"]) == ("user.updated", {"active": False})


def test_admin_cannot_lock_themselves_out(admin):
    assert code(admin.patch("/api/admin/users/1", json={"active": False})) == (409, "cannot_change_self")
    assert code(admin.patch("/api/admin/users/1", json={"is_admin": False})) == (409, "cannot_change_self")
    assert admin.patch("/api/admin/users/1", json={"first_name": "Jefa"}).status_code == 200


def test_unknown_user_is_404(admin):
    assert code(admin.patch("/api/admin/users/99", json={"active": False})) == (404, "user_not_found")
    assert code(admin.put("/api/admin/users/99/password", json={"password": "clave-larga"})) == (404, "user_not_found")


def test_password_change_closes_sessions_and_is_audited(admin, source):
    operator = client_as("SIM-OP01", "clave-op01")

    assert admin.put("/api/admin/users/2/password", json={"password": "nueva-clave"}).status_code == 204
    assert operator.get("/api/auth/me").status_code == 401
    client_as("SIM-OP01", "nueva-clave")
    assert any(e["action"] == "user.password_changed" and e["details"] is None for e in source.audit)


def test_audit_is_newest_first_and_filters_by_actor(admin, source):
    client_as("SIM-OP01", "clave-op01")
    rows = admin.get("/api/admin/audit").json()

    assert rows[0]["actor"] == "SIM-OP01" and rows[0]["action"] == "auth.login"
    assert {r["actor"] for r in admin.get("/api/admin/audit", params={"actor": "admin"}).json()} == {"admin"}


def test_update_logs_only_the_fields_that_changed(admin, source):
    admin.patch("/api/admin/users/2", json={"first_name": "Prueba", "last_name": "Otra", "active": True})

    assert source.audit[-1]["details"] == {"last_name": "Otra"}


def test_update_without_changes_logs_nothing(admin, source):
    before = len(source.audit)
    admin.patch("/api/admin/users/2", json={"first_name": "Prueba"})

    assert len(source.audit) == before


def test_user_actions_keep_an_optional_reason(admin, source):
    admin.post("/api/admin/users", json={**NEW, "reason": "Alta en el turno B"})
    admin.patch("/api/admin/users/2", json={"active": False, "reason": "Baja temporal"})
    admin.put("/api/admin/users/2/password", json={"password": "nueva-clave", "reason": "La olvidó"})

    assert [(e["action"], e["reason"]) for e in source.audit[-3:]] == [
        ("user.created", "Alta en el turno B"), ("user.updated", "Baja temporal"),
        ("user.password_changed", "La olvidó")]
