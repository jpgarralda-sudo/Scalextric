"""Preselect the incidents a new call could belong to (T41).

Pure function: no database and no AI. It only narrows the list; whether the call
is really about one of them is decided later (T42) and confirmed by a person.

It errs on the side of keeping candidates: an extra one costs a comparison,
a missing one splits a fire in two.
"""

import math
from dataclasses import dataclass
from datetime import timedelta

EARTH_RADIUS_KM = 6371
# In data/calls.json a caller is up to 3.9 km from another caller of the same fire
MAX_DISTANCE_KM = 5.0
# Chosen, not measured: the script only spans a few minutes
MAX_QUIET_TIME = timedelta(minutes=120)
# 'generic' is an incident nobody has classified yet
EVENT_TYPES = {"fire", "generic"}


@dataclass(frozen=True)
class Candidate:
    incident_id: int
    distance_km: float | None  # None: the call or the incident has no position


def _distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat_a, lon_a, lat_b, lon_b = map(math.radians, (*a, *b))
    h = (math.sin((lat_b - lat_a) / 2) ** 2
         + math.cos(lat_a) * math.cos(lat_b) * math.sin((lon_b - lon_a) / 2) ** 2)
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def _position(lat: float | None, lon: float | None) -> list[tuple[float, float]]:
    return [] if lat is None or lon is None else [(lat, lon)]


def find_candidates(call: dict, incidents: list[dict], calls: list[dict],
                    named_place: tuple[float, float] | None = None) -> list[Candidate]:
    """Open fire incidents near the call, nearest first; unknown distances last.

    call and calls have the shape of GET /api/calls, incidents that of
    GET /api/incidents. named_place is where the place named in the call is (T39).
    """
    call_points = _position(call["caller_lat"], call["caller_lon"]) + ([named_place] if named_place else [])
    candidates = []
    for incident in incidents:
        if (incident["closed_at"] is not None or incident["verification_status"] == "dismissed"
                or incident["event_type"] not in EVENT_TYPES):
            continue
        linked = [c for c in calls if c["incident_id"] == incident["id"]]
        # Only incidents fed by calls expire; one created by hand stays until it is closed
        if linked and call["received_at"] - max(c["received_at"] for c in linked) > MAX_QUIET_TIME:
            continue
        points = _position(incident["lat"], incident["lon"])
        for earlier in linked:
            points += _position(earlier["caller_lat"], earlier["caller_lon"])
        distance = min((_distance_km(a, b) for a in call_points for b in points), default=None)
        if distance is None or distance <= MAX_DISTANCE_KM:
            candidates.append(Candidate(incident["id"], distance))
    return sorted(candidates, key=lambda c: (c.distance_km is None, c.distance_km or 0, c.incident_id))
