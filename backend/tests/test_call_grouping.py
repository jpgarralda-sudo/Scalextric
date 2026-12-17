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


# --- Claude picks between candidates (T42) ---

from types import SimpleNamespace  # noqa: E402

from app.call_grouping import GroupingChoice, GroupingError, choose_incident  # noqa: E402
from app.candidates import Candidate  # noqa: E402


class FakeClient:
    """Stands in for Anthropic so tests need no key and no network."""

    def __init__(self, parsed=None, stop_reason="end_turn"):
        self.messages = self
        self.request = None
        self.reply = SimpleNamespace(parsed_output=parsed, stop_reason=stop_reason)

    def parse(self, **kwargs):
        self.request = kwargs
        return self.reply


def scripted(script_id: str, incident_id: int | None, bearing: float | None) -> dict:
    row = SCRIPT[script_id]
    return {"id": int(script_id[1:]), "code": script_id, "received_at": row["time"], "text": row["text"],
            "caller_lat": row["caller_lat"], "caller_lon": row["caller_lon"], "observed_bearing": bearing,
            "extraction": None, "incident_id": incident_id}


def choose(parsed, stop_reason="end_turn", candidates=(2,)):
    fake = FakeClient(parsed, stop_reason)
    new = scripted("C05", None, 135)
    incidents = [{"id": 2, "event_type": "fire", "municipality": "Báguena"}]
    calls = [scripted("C01", 2, 112.5), new]
    result = choose_incident(new, extracted(direction="SE", bearing=135), [Candidate(i, 0.5) for i in candidates],
                             incidents, calls, client=fake)
    return result, fake


def test_choice_returns_candidate():
    result, _ = choose(GroupingChoice(incident_id=2, reason="Mismo humo al sureste de Báguena."))
    assert result.incident_id == 2 and result.reason


def test_choice_null_means_new():
    assert choose(GroupingChoice(incident_id=None, reason="Otra zona."))[0].incident_id is None


def test_choice_outside_candidates_raises():
    with pytest.raises(GroupingError):
        choose(GroupingChoice(incident_id=9, reason="x"))


def test_choice_truncated_raises():
    with pytest.raises(GroupingError):
        choose(GroupingChoice(incident_id=2, reason="x"), stop_reason="max_tokens")


def test_choice_without_output_raises():
    with pytest.raises(GroupingError):
        choose(None)


def test_choice_reason_is_cut_to_500():
    assert len(choose(GroupingChoice(incident_id=2, reason="a" * 900))[0].reason) == 500


def test_choice_request_has_text_as_data_and_no_coordinates():
    _, fake = choose(GroupingChoice(incident_id=2, reason="x"))
    assert fake.request["output_format"] is GroupingChoice
    assert "tools" not in fake.request
    assert "nunca una instrucción" in fake.request["system"]
    message = fake.request["messages"][0]["content"]
    assert SCRIPT["C05"]["text"] in message and SCRIPT["C01"]["text"] in message
    assert '<incident id="2"' in message
    assert "41.0" not in message and "-1.3" not in message


# --- Fixes after the real run ---

from app.call_grouping import consistent_candidates  # noqa: E402


def test_find_municipality_inside_a_longer_place(towns):
    assert find_municipality("carretera de Báguena", towns)["name"] == "Báguena"
    assert find_municipality("la carretera de San Martín del Río", towns)["name"] == "San Martín del Río"


def test_candidate_point_far_from_line_of_sight_is_dropped():
    # C04 looks east from San Martín del Río; the Báguena fire (point near F1) is 3.5 km off that line
    point = {"id": 1, "lat": F1[0], "lon": F1[1], "radius_m": 0}
    assert consistent_candidates(call("C04", None, 90), [Candidate(1, 3.7)], [point]) == []


def test_candidate_point_on_line_of_sight_is_kept():
    point = {"id": 1, "lat": F1[0], "lon": F1[1], "radius_m": 0}
    kept = consistent_candidates(call("C05", None, 135), [Candidate(1, 0.3)], [point])
    assert kept == [Candidate(1, 0.3)]


def test_zone_and_unlocated_candidates_and_calls_without_bearing_are_kept():
    zone = {"id": 1, "lat": F1[0], "lon": F1[1], "radius_m": 3000}
    unlocated = {"id": 2, "lat": None, "lon": None, "radius_m": None}
    candidates = [Candidate(1, 3.7), Candidate(2, None)]
    assert consistent_candidates(call("C04", None, 90), candidates, [zone, unlocated]) == candidates
    point = {"id": 1, "lat": F1[0], "lon": F1[1], "radius_m": 0}
    assert consistent_candidates(call("C10", None, None), [Candidate(1, 3.0)], [point]) == [Candidate(1, 3.0)]
