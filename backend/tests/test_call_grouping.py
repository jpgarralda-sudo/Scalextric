"""Call grouping: pure helpers and Claude's choice between candidates. No network."""

import json
import math

import pytest

from app.call_extraction import ExtractedCall
from app.call_grouping import classify, estimate_location, find_municipality, nearest_municipality
from app.data_source import DATA_DIR, CsvSource

SCRIPT = {c["id"]: c for c in json.loads((DATA_DIR / "calls.json").read_text(encoding="utf-8"))["calls"]}
F1 = (41.035, -1.342)  # fictitious fire of the script, south-east of Báguena


@pytest.fixture(scope="module")
def towns():
    return CsvSource().list_municipalities()


def extracted(**overrides) -> ExtractedCall:
    fields = {"caller_place": None, "target_place": None, "direction": "unknown", "observed": ["smoke"],
              "danger": [], "secondhand": False, "bearing": None}
    return ExtractedCall(**(fields | overrides))


def call(script_id: str, incident_id: int = 1, bearing: float | None = None) -> dict:
    row = SCRIPT[script_id]
    return {"id": int(script_id[1:]), "incident_id": incident_id, "caller_lat": row["caller_lat"],
            "caller_lon": row["caller_lon"], "observed_bearing": bearing}


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    return 6371 * math.hypot(math.radians(b[0] - a[0]), math.radians(b[1] - a[1]) * math.cos(math.radians(a[0])))


def test_closure_rumour_is_road_closure():
    assert classify(extracted(observed=["road_closure"], secondhand=True)) == "road_closure"


def test_smoke_and_closure_is_fire():
    assert classify(extracted(observed=["smoke", "road_closure"])) == "fire"


def test_only_smell_is_fire():
    assert classify(extracted(observed=["smell"])) == "fire"


def test_find_municipality_ignores_accents_and_case(towns):
    assert find_municipality("baguena", towns)["name"] == "Báguena"
    assert find_municipality("Mordor", towns) is None
    assert find_municipality(None, towns) is None


def test_nearest_municipality(towns):
    assert nearest_municipality(SCRIPT["C01"]["caller_lat"], SCRIPT["C01"]["caller_lon"], towns) == "Báguena"


def test_estimate_fire_from_calls_crosses_bearings(towns):
    incident = {"id": 1, "event_type": "fire", "municipality": "Báguena"}
    lat, lon, radius = estimate_location(incident, [call("C03", bearing=0), call("C14", bearing=90)], towns)
    assert radius == 0 and km((lat, lon), F1) < 1


def test_estimate_ignores_other_incidents_calls(towns):
    incident = {"id": 1, "event_type": "fire", "municipality": "Báguena"}
    calls = [call("C03", bearing=0), call("C14", bearing=90), call("C08", incident_id=2, bearing=45)]
    lat, lon, _ = estimate_location(incident, calls, towns)
    assert km((lat, lon), F1) < 1


def test_estimate_without_positions_is_none(towns):
    incident = {"id": 1, "event_type": "fire", "municipality": "Báguena"}
    unplaced = {"id": 2, "incident_id": 1, "caller_lat": None, "caller_lon": None, "observed_bearing": None}
    assert estimate_location(incident, [unplaced], towns) is None


def test_estimate_closure_is_municipality_point(towns):
    incident = {"id": 1, "event_type": "road_closure", "municipality": "Báguena"}
    town = find_municipality("Báguena", towns)
    assert estimate_location(incident, [call("C07")], towns) == (town["lat"], town["lon"], 0)


def test_estimate_closure_without_municipality_is_none(towns):
    assert estimate_location({"id": 1, "event_type": "road_closure", "municipality": None}, [], towns) is None
