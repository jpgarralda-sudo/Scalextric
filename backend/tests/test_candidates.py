import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.candidates import find_candidates

DATA = Path(__file__).resolve().parents[2] / "data"
NOW = datetime(2026, 12, 17, 17, 0, tzinfo=timezone.utc)
HERE = (41.0, -1.35)
NEAR = (41.01, -1.35)  # about 1 km north of HERE
FAR = (41.2, -1.35)  # about 22 km north of HERE


def incident(incident_id, point=NEAR, **changes):
    return {"id": incident_id, "event_type": "fire", "lat": point[0] if point else None,
            "lon": point[1] if point else None, "created_at": NOW, "verification_status": "unverified",
            "closed_at": None, **changes}


def call(point=HERE, at=NOW, incident_id=None):
    return {"caller_lat": point[0] if point else None, "caller_lon": point[1] if point else None,
            "received_at": at, "incident_id": incident_id}


def ids(candidates):
    return [c.incident_id for c in candidates]


def test_a_near_incident_is_a_candidate_with_its_distance():
    [found] = find_candidates(call(), [incident(1)], [])

    assert found.incident_id == 1
    assert 1.0 < found.distance_km < 1.2


def test_a_far_incident_is_not():
    assert find_candidates(call(), [incident(1, FAR)], []) == []


def test_nearest_comes_first():
    incidents = [incident(1, (41.04, -1.35)), incident(2, NEAR)]

    assert ids(find_candidates(call(), incidents, [])) == [2, 1]


def test_closed_and_dismissed_incidents_are_left_out():
    incidents = [incident(1, closed_at=NOW), incident(2, verification_status="dismissed")]

    assert find_candidates(call(), incidents, []) == []


def test_only_fires_and_unclassified_incidents_count():
    incidents = [incident(1, event_type="traffic_accident"), incident(2, event_type="generic")]

    assert ids(find_candidates(call(), incidents, [])) == [2]


def test_linked_callers_count_as_positions_of_the_incident():
    earlier = call(NEAR, incident_id=1)

    assert ids(find_candidates(call(), [incident(1, point=None)], [earlier])) == [1]
    assert ids(find_candidates(call(), [incident(1, FAR)], [earlier])) == [1]


def test_an_incident_quiet_for_too_long_is_left_out():
    old = call(NEAR, at=NOW - timedelta(minutes=121), incident_id=1)

    assert find_candidates(call(), [incident(1)], [old]) == []


def test_a_recent_call_keeps_an_old_incident_alive():
    calls = [call(NEAR, at=NOW - timedelta(hours=5), incident_id=1),
             call(NEAR, at=NOW - timedelta(minutes=10), incident_id=1)]

    assert ids(find_candidates(call(), [incident(1)], calls)) == [1]


def test_an_open_incident_without_calls_is_kept_whatever_its_age():
    # Created by hand: its clock is not the one of the simulated calls
    old = incident(1, created_at=NOW - timedelta(hours=8))

    assert ids(find_candidates(call(), [old], [])) == [1]


def test_a_call_without_position_cannot_rule_anything_out():
    found = find_candidates(call(point=None), [incident(1), incident(2, FAR)], [])

    assert ids(found) == [1, 2]
    assert [c.distance_km for c in found] == [None, None]


def test_an_incident_without_position_goes_last():
    found = find_candidates(call(), [incident(1, point=None), incident(2)], [])

    assert ids(found) == [2, 1]
    assert found[1].distance_km is None


def test_the_place_named_in_the_call_also_counts():
    named = (41.19, -1.35)

    assert ids(find_candidates(call(), [incident(1, FAR)], [], named_place=named)) == [1]


def test_script_never_hides_the_right_fire_and_skips_distant_ones():
    """Replays data/calls.json. The answers are only used here, never by the function."""
    calls = json.loads((DATA / "calls.json").read_text(encoding="utf-8"))["calls"]
    answers = json.loads((DATA / "calls_answers.json").read_text(encoding="utf-8"))["answers"]
    truth = {a["call_id"]: a["incident_id"] for a in answers if a["type"] == "fire"}
    incidents, received = {}, []

    for item in calls:
        fire = truth.get(item["id"])
        if fire is None:
            continue
        at = NOW.replace(**dict(zip(("hour", "minute", "second"), map(int, item["time"].split(":")))))
        new = call((item["caller_lat"], item["caller_lon"]), at)
        found = set(ids(find_candidates(new, list(incidents.values()), received)))

        if fire in incidents:
            assert fire in found, item["id"]
        # F3 is more than 30 km from the other two fires
        assert not found & ({"F1", "F2"} if fire == "F3" else {"F3"}), item["id"]

        incidents.setdefault(fire, incident(fire, point=None, created_at=at))
        received.append({**new, "incident_id": fire})
