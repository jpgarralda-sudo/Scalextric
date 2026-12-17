"""Loading the scripted test calls (data/calls.json) from the admin area. In memory only."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app import call_seed
from app.call_seed import build_seed, load_script
from app.data_source import CsvSource, get_source
from app.main import app

MADRID = ZoneInfo("Europe/Madrid")
NOW = datetime(2026, 12, 17, 18, 30, 0, tzinfo=MADRID)
SCRIPT = [
    {"id": "C01", "time": "17:02:10", "caller_lat": 41.04, "caller_lon": -1.35, "text": "Veo humo."},
    {"id": "C02", "time": "17:03:00", "caller_lat": 41.05, "caller_lon": -1.36, "text": "Huele a quemado."},
    {"id": "C03", "time": "17:05:10", "caller_lat": None, "caller_lon": None, "text": "Hay llamas."},
]
FILES = {
    "bases.csv": "name,municipality_code,lat,lon\nBase A,,40.0,-1.0\n",
    "vehicles.csv": "call_sign,type,min_crew,water_capacity_l,fuel_percent,base,status\n",
    "personnel.csv": "call_sign,vehicle\n",
}


@pytest.fixture
def source(tmp_path, monkeypatch):
    for name, text in FILES.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    source = CsvSource(tmp_path)
    source.add_user("admin", "clave-admin", is_admin=True)
    source.add_user("SIM-OP01", "clave-op01")
    frozen = datetime.now(MADRID)  # fixed, so the minute in the codes cannot change mid-test
    monkeypatch.setattr(call_seed, "now", lambda: frozen)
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


def test_build_seed_keeps_spacing_and_ends_now():
    calls = build_seed(SCRIPT, NOW)

    assert [c["received_at"] for c in calls] == [NOW - timedelta(minutes=3), NOW - timedelta(minutes=2, seconds=10), NOW]
    assert [c["code"] for c in calls] == ["C01-1712-1830", "C02-1712-1830", "C03-1712-1830"]
    assert [(c["caller_lat"], c["caller_lon"], c["text"]) for c in calls] == [
        (41.04, -1.35, "Veo humo."), (41.05, -1.36, "Huele a quemado."), (None, None, "Hay llamas.")]


def test_build_seed_on_real_script():
    script = load_script()
    calls = build_seed(script, NOW)

    assert len(calls) == 20
    assert max(c["received_at"] for c in calls) == NOW
    assert all(c["code"].startswith(row["id"] + "-") for c, row in zip(calls, script))


def test_admin_seeds_twenty_calls(admin):
    response = admin.post("/api/admin/calls/seed", json={})

    assert response.status_code == 201
    assert response.json() == {"count": 20}
    assert len(admin.get("/api/calls").json()) == 20


def test_second_seed_same_minute_is_rejected(admin):
    admin.post("/api/admin/calls/seed", json={})
    response = admin.post("/api/admin/calls/seed", json={})

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "seed_already_loaded"
    assert len(admin.get("/api/calls").json()) == 20


def test_seed_rejected_whole_when_one_code_exists(admin):
    taken = build_seed(load_script(), call_seed.now())[4]["code"]  # C05 of this load
    assert admin.post("/api/calls", json={"code": taken, "text": "Llamada manual."}).status_code == 201

    response = admin.post("/api/admin/calls/seed", json={})

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "seed_already_loaded"
    assert len(admin.get("/api/calls?include_history=true").json()) == 1


def test_operator_cannot_seed(source):
    operator = client_as("SIM-OP01", "clave-op01")

    response = operator.post("/api/admin/calls/seed", json={})

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "forbidden"
    assert operator.get("/api/calls?include_history=true").json() == []


def test_seed_is_audited(admin, source):
    admin.post("/api/admin/calls/seed", json={"reason": "Prueba del turno"})

    received = [e for e in source.audit if e["action"] == "call.received"]
    seeded = [e for e in source.audit if e["action"] == "calls.seeded"]
    assert len(received) == 20 and all(e["actor"] == "admin" for e in received)
    assert len(seeded) == 1
    assert seeded[0]["actor"] == "admin"
    assert seeded[0]["details"] == {"count": 20}
    assert seeded[0]["reason"] == "Prueba del turno"
