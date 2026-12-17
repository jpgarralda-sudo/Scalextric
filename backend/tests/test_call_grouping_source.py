"""Data-source writes for call grouping (CsvSource, in memory)."""

from datetime import datetime, timezone

import pytest

from app.data_source import Conflict, CsvSource

FIRE = {"event_type": "fire", "custom_type": None, "municipality": "Báguena", "description": "Humo",
        "lat": 41.04, "lon": -1.35}


@pytest.fixture
def source():
    source = CsvSource()
    source.create_call({"code": "C01", "received_at": datetime.now(timezone.utc), "text": "Veo humo",
                        "caller_lat": 41.04, "caller_lon": -1.35}, "SIM-T01")
    return source


def test_ai_incident_keeps_origin_and_radius(source):
    incident = source.create_incident({**FIRE, "radius_m": 3000}, "ai", origin="ai", details={"call_id": 1})
    assert incident["origin"] == "ai" and incident["created_by"] == "ai"
    assert incident["radius_m"] == 3000 and incident["verification_status"] == "unverified"
    assert source.list_audit()[0]["details"] == {"call_id": 1}


def test_manual_incident_has_zero_radius(source):
    assert source.create_incident(FIRE, "SIM-T01")["radius_m"] == 0


def test_unlocated_incident_has_no_radius(source):
    assert source.create_incident({**FIRE, "lat": None, "lon": None}, "ai", origin="ai")["radius_m"] is None


def test_set_call_incident_only_if_ungrouped_conflicts(source):
    incident = source.create_incident(FIRE, "ai", origin="ai")
    source.set_call_incident(1, incident["id"], "Motivo", "ai", "call.grouped", only_if_ungrouped=True)
    with pytest.raises(Conflict) as error:
        source.set_call_incident(1, incident["id"], "Motivo", "ai", "call.grouped", only_if_ungrouped=True)
    assert error.value.code == "call_already_grouped"


def test_set_call_incident_writes_reason_and_audit(source):
    incident = source.create_incident(FIRE, "ai", origin="ai")
    call = source.set_call_incident(1, incident["id"], "Mismo humo", "ai", "call.grouped",
                                    details={"requested_by": "SIM-T01"})
    assert call["incident_id"] == incident["id"] and call["grouping_reason"] == "Mismo humo"
    entry = source.list_audit()[0]
    assert (entry["action"], entry["actor"], entry["entity_id"]) == ("call.grouped", "ai", 1)
    assert entry["details"] == {"requested_by": "SIM-T01"}


def test_set_call_incident_unknown_call_is_none(source):
    assert source.set_call_incident(99, None, "x", "ai", "call.grouped") is None


def test_relocate_logs_only_on_change(source):
    incident = source.create_incident({**FIRE, "radius_m": 3000}, "ai", origin="ai")
    before = len(source.list_audit())
    source.relocate_incident(incident["id"], 41.04, -1.35, 3000, "ai")
    assert len(source.list_audit()) == before
    source.relocate_incident(incident["id"], 41.03, -1.34, 0, "ai")
    entry = source.list_audit()[0]
    assert entry["action"] == "incident.relocated"
    assert entry["details"] == {"from": [41.04, -1.35, 3000], "to": [41.03, -1.34, 0]}
    moved = source.list_incidents()[0]
    assert (moved["lat"], moved["lon"], moved["radius_m"]) == (41.03, -1.34, 0)


def test_save_extraction_sets_bearing(source):
    source.save_extraction(1, {"direction": "ESE"}, 112.5)
    call = source.list_calls(include_history=True)[0]
    assert call["observed_bearing"] == 112.5 and call["extraction"] == {"direction": "ESE"}
