"""Estimate where a fire is from several calls known to be about the same fire.

Pure functions, standard library only. Each sighting is where the caller is and,
optionally, the compass bearing they looked along (degrees, clockwise from north,
like calls.observed_bearing).

Rules:
- Two or more bearings that cross ahead of the callers give a point: the mean of
  the valid crossings.
- A crossing is not valid if the lines are less than MIN_CROSSING_ANGLE_DEG apart,
  if it lies behind either caller, or if it is more than MAX_CROSSING_DISTANCE_M
  from either caller.
- No valid crossing but at least one bearing: a zone of FALLBACK_ZONE_RADIUS_M,
  centred FALLBACK_ZONE_RADIUS_M ahead of the first sighting that has a bearing.
- No bearing at all: a zone of NO_BEARING_ZONE_RADIUS_M at the centre of the callers.
- Empty list: ValueError.
"""

import math
from dataclasses import dataclass
from itertools import combinations

EARTH_RADIUS_M = 6_371_000
MIN_CROSSING_ANGLE_DEG = 10
MAX_CROSSING_DISTANCE_M = 15_000
FALLBACK_ZONE_RADIUS_M = 3000
NO_BEARING_ZONE_RADIUS_M = 5000


@dataclass(frozen=True)
class Sighting:
    lat: float
    lon: float
    bearing: float | None = None


@dataclass(frozen=True)
class FireLocation:
    kind: str  # "point" or "zone"
    lat: float
    lon: float
    radius_m: float  # 0 for a point


class _Plane:
    """Flat metres (east, north) around a reference point. Accurate to metres within ~15 km."""

    def __init__(self, ref_lat: float, ref_lon: float):
        self.ref_lat = ref_lat
        self.ref_lon = ref_lon
        self._east_per_deg = math.radians(1) * EARTH_RADIUS_M * math.cos(math.radians(ref_lat))
        self._north_per_deg = math.radians(1) * EARTH_RADIUS_M

    def to_xy(self, lat: float, lon: float) -> tuple[float, float]:
        return ((lon - self.ref_lon) * self._east_per_deg, (lat - self.ref_lat) * self._north_per_deg)

    def to_latlon(self, x: float, y: float) -> tuple[float, float]:
        return (self.ref_lat + y / self._north_per_deg, self.ref_lon + x / self._east_per_deg)


def _direction(bearing_deg: float) -> tuple[float, float]:
    """Unit vector (east, north) for a compass bearing."""
    rad = math.radians(bearing_deg)
    return (math.sin(rad), math.cos(rad))


def _crossing(p1, d1, p2, d2):
    """Where ray p1 + t*d1 meets ray p2 + s*d2, or None if the crossing is not valid."""
    cross = d1[0] * d2[1] - d1[1] * d2[0]  # sine of the angle between the two directions
    if abs(cross) < math.sin(math.radians(MIN_CROSSING_ANGLE_DEG)):
        return None  # lines (nearly) parallel, in either direction
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    t = (dx * d2[1] - dy * d2[0]) / cross  # metres from the first caller (directions are unit length)
    s = (dx * d1[1] - dy * d1[0]) / cross  # metres from the second caller
    if t <= 0 or s <= 0:
        return None  # behind someone
    if t > MAX_CROSSING_DISTANCE_M or s > MAX_CROSSING_DISTANCE_M:
        return None  # too far from someone
    return (p1[0] + t * d1[0], p1[1] + t * d1[1])


def sight_offset_m(sighting: Sighting, lat: float, lon: float) -> float:
    """How far a point is from the sighting's line of sight, in metres.

    Ahead of the caller: the perpendicular distance to the line. Behind: the distance to the caller.
    """
    plane = _Plane(sighting.lat, sighting.lon)
    x, y = plane.to_xy(lat, lon)
    dx, dy = _direction(sighting.bearing)
    return abs(x * dy - y * dx) if x * dx + y * dy > 0 else math.hypot(x, y)


def locate_fire(sightings: list[Sighting]) -> FireLocation:
    if not sightings:
        raise ValueError("at least one sighting is needed")

    centre_lat = sum(s.lat for s in sightings) / len(sightings)
    centre_lon = sum(s.lon for s in sightings) / len(sightings)
    plane = _Plane(centre_lat, centre_lon)

    with_bearing = [s for s in sightings if s.bearing is not None]
    if not with_bearing:
        return FireLocation("zone", centre_lat, centre_lon, NO_BEARING_ZONE_RADIUS_M)

    rays = [(plane.to_xy(s.lat, s.lon), _direction(s.bearing)) for s in with_bearing]
    crossings = [
        point
        for (p1, d1), (p2, d2) in combinations(rays, 2)
        if (point := _crossing(p1, d1, p2, d2)) is not None
    ]
    if crossings:
        x = sum(c[0] for c in crossings) / len(crossings)
        y = sum(c[1] for c in crossings) / len(crossings)
        lat, lon = plane.to_latlon(x, y)
        return FireLocation("point", lat, lon, 0)

    (px, py), (dx, dy) = rays[0]
    lat, lon = plane.to_latlon(px + FALLBACK_ZONE_RADIUS_M * dx, py + FALLBACK_ZONE_RADIUS_M * dy)
    return FireLocation("zone", lat, lon, FALLBACK_ZONE_RADIUS_M)
