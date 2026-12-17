"""Calls API (T26): receive and list. In memory only, never the shared database."""

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.data_source import CsvSource
from app.main import app
from tests.conftest import TEST_USER, logged_in_client

MADRID = ZoneInfo("Europe/Madrid")
C01 = {"code": "C01", "time": "17:02:10", "caller_lat": 41.040631, "caller_lon": -1.357882,
       "text": "Veo humo desde Báguena, hacia el monte."}


@pytest.fixture
def source():
    return CsvSource()


@pytest.fixture
def client(source):
    yield logged_in_client(source)
    app.dependency_overrides.clear()


def assert_error(response, status_code, code):
    assert response.status_code == status_code
    detail = response.json()["detail"]
    assert detail["code"] == code and detail["message"]


def test_both_routes_need_a_session(client):
    anonymous = TestClient(app)
    assert_error(anonymous.get("/api/calls"), 401, "not_authenticated")
    assert_error(anonymous.post("/api/calls", json=C01), 401, "not_authenticated")


def test_post_returns_the_contract_shape_and_the_call_is_listed(client):
    response = client.post("/api/calls", json=C01)
    assert response.status_code == 201
    call = response.json()
    expected_at = datetime.combine(datetime.now(MADRID).date(), time(17, 2, 10), MADRID)
    received_at = datetime.fromisoformat(call.pop("received_at"))
    assert received_at == expected_at and received_at.utcoffset() == expected_at.utcoffset()  # Madrid time
    assert call == {"id": 1, "code": "C01", "text": C01["text"], "caller_lat": 41.040631, "caller_lon": -1.357882,
                    "observed_bearing": None, "extraction": None, "incident_id": None, "grouping_reason": None}
    assert [c["code"] for c in client.get("/api/calls").json()] == ["C01"]


def test_post_without_time_or_position_uses_now_and_no_location(client):
    before = datetime.now(MADRID)
    call = client.post("/api/calls", json={"code": "C02", "text": "Huele a humo."}).json()
    assert before <= datetime.fromisoformat(call["received_at"]) <= datetime.now(MADRID)
    assert call["caller_lat"] is None and call["caller_lon"] is None


def test_list_goes_from_newest_to_oldest_and_ties_by_id(client):
    for code, at in (("C01", "17:02:10"), ("C02", "17:02:45"), ("C03", "17:02:10")):
        assert client.post("/api/calls", json={**C01, "code": code, "time": at}).status_code == 201
    assert [c["code"] for c in client.get("/api/calls").json()] == ["C02", "C03", "C01"]


def test_repeated_code_is_rejected_and_not_saved(client):
    assert client.post("/api/calls", json=C01).status_code == 201
    assert_error(client.post("/api/calls", json={**C01, "text": "Otra vez"}), 409, "call_code_taken")
    assert len(client.get("/api/calls").json()) == 1


@pytest.mark.parametrize("change", [
    {"code": None}, {"text": None}, {"code": ""}, {"text": "   "}, {"code": "C" * 21}, {"text": "x" * 2001},
    {"time": "25:00:00"}, {"caller_lat": 91}, {"caller_lon": -181}, {"caller_lat": None}, {"caller_lon": None},
    {"extraction": {"place": "Báguena"}},
])
def test_malformed_input_is_422_with_the_api_error_shape(client, change):
    body = {k: v for k, v in {**C01, **change}.items() if v is not None}
    assert_error(client.post("/api/calls", json=body), 422, "invalid_request")
    assert client.get("/api/calls").json() == []


def test_each_received_call_goes_to_audit_log(client, source):
    call_id = client.post("/api/calls", json=C01).json()["id"]
    assert [(e["actor"], e["action"], e["entity_type"], e["entity_id"]) for e in source.audit
            if e["action"] == "call.received"] == [(TEST_USER, "call.received", "call", call_id)]


def _add_old_call(client, source, code, age):
    """A call received `age` ago: created through the API, then its time moved back in memory."""
    call_id = client.post("/api/calls", json={**C01, "code": code}).json()["id"]
    next(c for c in source._calls if c["id"] == call_id)["received_at"] = datetime.now(timezone.utc) - age


def test_list_hides_calls_older_than_24_hours(client, source):
    _add_old_call(client, source, "OLD", timedelta(hours=25))
    client.post("/api/calls", json={**C01, "code": "NEW", "time": None})

    assert [c["code"] for c in client.get("/api/calls").json()] == ["NEW"]
    assert [c["code"] for c in client.get("/api/calls?include_history=true").json()] == ["NEW", "OLD"]


def test_call_exactly_24_hours_old_is_still_recent(client, source):
    _add_old_call(client, source, "EDGE", timedelta(hours=24) - timedelta(seconds=2))
    _add_old_call(client, source, "PAST", timedelta(hours=24, seconds=1))

    assert [c["code"] for c in client.get("/api/calls").json()] == ["EDGE"]
