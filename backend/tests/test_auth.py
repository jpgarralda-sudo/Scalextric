from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.auth import hash_token
from app.data_source import CsvSource, get_source
from app.main import app
from app.passwords import hash_password, verify_password

FILES = {
    "bases.csv": "name,municipality_code,lat,lon\nBase A,,40.0,-1.0\n",
    "vehicles.csv": "call_sign,type,min_crew,water_capacity_l,fuel_percent,base,status\n",
    "personnel.csv": "call_sign,vehicle\n",
}


@pytest.fixture
def source(tmp_path):
    for name, text in FILES.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    source = CsvSource(tmp_path)
    source.add_user("SIM-OP01", "clave-buena")
    app.dependency_overrides[get_source] = lambda: source
    yield source
    app.dependency_overrides.clear()


@pytest.fixture
def client(source):
    return TestClient(app)


def login(client, username="SIM-OP01", password="clave-buena"):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def test_hash_is_scrypt_and_verifies():
    stored = hash_password("clave-buena")

    assert stored.startswith("scrypt$16384$8$1$") and "clave-buena" not in stored
    assert hash_password("clave-buena") != stored  # random salt
    assert verify_password("clave-buena", stored)
    assert not verify_password("otra", stored)
    assert not verify_password("clave-buena", None)


def test_login_sets_httponly_cookie_and_returns_user_without_hash(client):
    response = login(client)

    assert response.status_code == 200
    assert response.json() == {"id": 1, "username": "SIM-OP01", "first_name": "Prueba",
                               "last_name": "Simulada", "is_admin": False}
    cookie = response.headers["set-cookie"].lower()
    assert "session=" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    assert "max-age=28800" in cookie


def test_wrong_password_and_unknown_user_get_same_401(client):
    wrong, unknown = login(client, password="mala"), login(client, username="NADIE")

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": {
        "code": "invalid_credentials", "message": "Usuario o contraseña incorrectos."}}


def test_inactive_user_cannot_login(client, source):
    source.add_user("SIM-OP09", "clave-buena", active=False)

    assert login(client, username="SIM-OP09").json()["detail"]["code"] == "invalid_credentials"


@pytest.mark.parametrize("path", ["/api/vehicles", "/api/bases", "/api/municipalities", "/api/auth/me"])
def test_protected_route_without_cookie_is_401(client, path):
    response = client.get(path)

    assert response.status_code == 401
    assert response.json()["detail"] == {"code": "not_authenticated", "message": "Inicia sesión para continuar."}


def test_me_returns_session_user(client):
    login(client)

    assert client.get("/api/auth/me").json()["username"] == "SIM-OP01"


def test_logout_invalidates_old_cookie(client):
    login(client)
    old = client.cookies.get("session")

    assert client.post("/api/auth/logout").status_code == 204
    other = TestClient(app, cookies={"session": old})
    assert other.get("/api/auth/me").status_code == 401


def test_logout_without_session_is_204(client):
    assert client.post("/api/auth/logout").status_code == 204


def test_expired_session_is_401(client, source):
    source.create_session(1, hash_token("caducado"), datetime.now(timezone.utc) - timedelta(seconds=1))
    client.cookies.set("session", "caducado")

    assert client.get("/api/auth/me").status_code == 401


def test_deactivated_user_loses_access(client, source):
    login(client)
    source.find_user("SIM-OP01")["active"] = False

    assert client.get("/api/auth/me").status_code == 401


def test_health_is_public(client):
    assert client.get("/health").status_code == 200


def test_huge_password_is_rejected_before_hashing(client):
    response = login(client, password="x" * 10_000)

    assert response.status_code == 422


def test_malformed_stored_hash_answers_like_a_wrong_password(client, source):
    source.find_user("SIM-OP01")["password_hash"] = "not-a-hash"

    assert login(client).json()["detail"]["code"] == "invalid_credentials"


def test_login_again_revokes_the_previous_session(client):
    login(client)
    old = client.cookies.get("session")
    login(client)

    assert TestClient(app, cookies={"session": old}).get("/api/auth/me").status_code == 401


def fail(client, times, username="SIM-OP01"):
    for _ in range(times):
        login(client, username=username, password="mala")


def test_five_failures_block_even_the_right_password(client, source):
    fail(client, 5)
    response = login(client)

    assert response.status_code == 429
    assert response.json()["detail"] == {
        "code": "too_many_attempts",
        "message": "Demasiados intentos fallidos. Espera 15 minutos y vuelve a probar."}
    assert source.audit[-1]["action"] == "auth.login_blocked"


def test_four_failures_still_let_the_right_password_in(client):
    fail(client, 4)

    assert login(client).status_code == 200


def test_failures_older_than_15_minutes_do_not_count(client, source):
    fail(client, 5)
    for entry in source.audit:
        entry["occurred_at"] -= timedelta(minutes=16)

    assert login(client).status_code == 200


def test_a_good_login_resets_the_count(client):
    fail(client, 4)
    login(client)
    fail(client, 1)

    assert login(client).status_code == 200


def test_unknown_usernames_are_blocked_the_same_way(client):
    fail(client, 5, username="NADIE")

    assert login(client, username="NADIE").status_code == 429


def test_a_burst_of_parallel_attempts_still_tries_only_five_passwords(client, source):
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=10) as pool:
        codes = list(pool.map(lambda _: login(client, password="mala").status_code, range(10)))

    assert sorted(codes) == [401] * 5 + [429] * 5
    assert sum(e["action"] == "auth.login_failed" for e in source.audit) == 5
