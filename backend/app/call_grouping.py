"""Group calls into incidents and estimate where each incident is (part C of incidents).

Claude reads (call_extraction, T38) and picks between candidates (T42); everything with numbers
is code: candidates.py preselects, triangulation.py places, and nothing here takes coordinates
from Claude.
"""

import math
import unicodedata
from typing import Literal

from app.call_extraction import ExtractedCall
from app.triangulation import Sighting, locate_fire

SEEN = {"smoke", "flames", "smell"}


def classify(extraction: ExtractedCall) -> Literal["fire", "road_closure"]:
    """A road closure only when the caller talks about a closure and perceives no fire."""
    observed = set(extraction.observed)
    return "road_closure" if "road_closure" in observed and not observed & SEEN else "fire"


def _plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()


def find_municipality(name: str | None, municipalities: list[dict]) -> dict | None:
    if not name:
        return None
    return next((m for m in municipalities if _plain(m["name"]) == _plain(name.strip())), None)


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Equirectangular distance: enough to compare towns a few km apart."""
    dlat, dlon = math.radians(b[0] - a[0]), math.radians(b[1] - a[1]) * math.cos(math.radians(a[0]))
    return 6371 * math.hypot(dlat, dlon)


def nearest_municipality(lat: float, lon: float, municipalities: list[dict]) -> str:
    return min(municipalities, key=lambda m: _km((lat, lon), (m["lat"], m["lon"])))["name"]


def estimate_location(incident: dict, calls: list[dict],
                      municipalities: list[dict]) -> tuple[float, float, float] | None:
    """(lat, lon, radius_m) of an AI incident, or None when nothing places it."""
    if incident["event_type"] == "road_closure":
        town = find_municipality(incident["municipality"], municipalities)
        return (town["lat"], town["lon"], 0) if town else None
    sightings = [Sighting(c["caller_lat"], c["caller_lon"],
                          None if c["observed_bearing"] is None else float(c["observed_bearing"]))
                 for c in calls if c["incident_id"] == incident["id"] and c["caller_lat"] is not None]
    if not sightings:
        return None
    place = locate_fire(sightings)
    return place.lat, place.lon, place.radius_m
