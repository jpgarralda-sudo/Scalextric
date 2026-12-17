import pytest
from fastapi.testclient import TestClient

from app.data_source import CsvSource, get_source
from app.main import app
from tests.conftest import logged_in_client

MUNICIPALITIES = "ine_code,name,lat,lon,source\n44050,Calamocha,40.913903,-1.295167,x\n44023,Allueva,40.985184,-1.042391,x\n"
BASES = "name,municipality_code,lat,lon\nBase A,,40.0,-1.0\nBase B,44050,40.9,-1.3\n"
GAZETTEER = (
    "ine_code,name,municipality,type,lat,lon,source,retrieved_at,notes,aliases,ngbe_id\n"
    "44050000100,Calamocha,Calamocha,municipality,40.913903,-1.295167,x,,,,\n"
    "44050000200,Collados,Calamocha,locality,40.990131,-1.164215,x,,,,\n"
    "44023000200,Otra pedania,Allueva,locality,40.9,-1.05,x,,,,\n"
    ",El Colladillo,Calamocha,place,40.918884,-1.123779,x,,,,N1\n"
    ",Ermita de prueba,Calamocha,hermitage,40.92,-1.29,x,,,,N2\n"
)


@pytest.fixture
def client(tmp_path):
    """API on small fictitious CSV files; no database needed."""
    (tmp_path / "municipalities.csv").write_text(MUNICIPALITIES, encoding="utf-8")
    (tmp_path / "bases.csv").write_text(BASES, encoding="utf-8")
    (tmp_path / "gazetteer.csv").write_text(GAZETTEER, encoding="utf-8")
    for name in ("vehicles.csv", "personnel.csv"):
        (tmp_path / name).write_text("call_sign,vehicle\n", encoding="utf-8")
    yield logged_in_client(CsvSource(tmp_path))
    app.dependency_overrides.clear()


def test_municipalities_in_contract_shape(client):
    response = client.get("/api/municipalities")
    assert response.status_code == 200
    assert response.json() == [
        {"ine_code": "44050", "name": "Calamocha", "lat": 40.913903, "lon": -1.295167},
        {"ine_code": "44023", "name": "Allueva", "lat": 40.985184, "lon": -1.042391},
    ]


def test_bases_have_ids_in_file_order_and_null_code_outside_jiloca(client):
    response = client.get("/api/bases")
    assert response.status_code == 200
    assert response.json() == [
        {"id": 1, "name": "Base A", "municipality_code": None, "lat": 40.0, "lon": -1.0},
        {"id": 2, "name": "Base B", "municipality_code": "44050", "lat": 40.9, "lon": -1.3},
    ]


def test_localities_are_only_the_villages_of_a_municipality(client):
    response = client.get("/api/localities")
    assert response.status_code == 200
    assert response.json() == [
        {"ine_code": "44050000200", "name": "Collados", "municipality": "Calamocha", "lat": 40.990131, "lon": -1.164215},
        {"ine_code": "44023000200", "name": "Otra pedania", "municipality": "Allueva", "lat": 40.9, "lon": -1.05},
    ]


def test_localities_need_a_login():
    app.dependency_overrides.clear()
    assert TestClient(app).get("/api/localities").status_code == 401
