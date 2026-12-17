import math

import pytest

from app.triangulation import Sighting, locate_fire

EARTH_RADIUS_M = 6_371_000


def distance_m(lat1, lon1, lat2, lon2):
    """Great-circle distance in metres (haversine), independent of the code under test."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def offset(lat, lon, east_m, north_m):
    """Move a point a given number of metres east and north (flat approximation, fine for a few km)."""
    dlat = math.degrees(north_m / EARTH_RADIUS_M)
    dlon = math.degrees(east_m / (EARTH_RADIUS_M * math.cos(math.radians(lat))))
    return lat + dlat, lon + dlon


ORIGIN = (41.0, -1.35)


def test_two_crossing_bearings_give_a_point():
    result = locate_fire([
        Sighting(41.040631, -1.357882, 112.5),
        Sighting(41.017879, -1.337691, 0),
    ])
    assert result.kind == "point"
    assert result.radius_m == 0
    assert distance_m(result.lat, result.lon, 41.035, -1.342) < 600


def test_three_bearings_meeting_at_one_place_give_that_point():
    target = offset(*ORIGIN, 0, 5000)
    a = Sighting(*ORIGIN, 0)
    b = Sighting(*offset(*target, -5000, 0), 90)
    c = Sighting(*offset(*target, 5000, 0), 270)  # b and c face each other on one line: that pair is not used
    result = locate_fire([a, b, c])
    assert result.kind == "point"
    assert distance_m(result.lat, result.lon, *target) < 5


def test_sighting_without_bearing_is_ignored_when_bearings_cross():
    target = offset(*ORIGIN, 0, 5000)
    result = locate_fire([
        Sighting(*ORIGIN, 0),
        Sighting(*offset(*target, -5000, 0), 90),
        Sighting(41.2, -1.1),
    ])
    assert result.kind == "point"
    assert distance_m(result.lat, result.lon, *target) < 5


def test_single_bearing_gives_zone_3000_m_ahead():
    result = locate_fire([Sighting(*ORIGIN, 90)])
    assert result.kind == "zone"
    assert result.radius_m == 3000
    assert distance_m(*ORIGIN, result.lat, result.lon) == pytest.approx(3000, abs=10)
    assert result.lat == pytest.approx(ORIGIN[0], abs=1e-4)  # due east: same latitude
    assert result.lon > ORIGIN[1]


def test_zone_is_centred_ahead_of_the_first_sighting_with_a_bearing():
    result = locate_fire([
        Sighting(41.2, -1.1),
        Sighting(*ORIGIN, 0),
        Sighting(41.3, -1.0, 180),
    ])
    assert result.kind == "zone"
    expected = offset(*ORIGIN, 0, 3000)
    assert distance_m(result.lat, result.lon, *expected) < 10


def test_no_bearings_gives_zone_5000_m_at_the_centre_of_the_callers():
    result = locate_fire([Sighting(41.0, -1.4), Sighting(41.1, -1.2)])
    assert result.kind == "zone"
    assert result.radius_m == 5000
    assert result.lat == pytest.approx(41.05, abs=1e-4)
    assert result.lon == pytest.approx(-1.3, abs=1e-4)


def test_single_sighting_without_bearing_gives_zone_at_the_caller():
    result = locate_fire([Sighting(*ORIGIN)])
    assert result.kind == "zone"
    assert result.radius_m == 5000
    assert distance_m(result.lat, result.lon, *ORIGIN) < 1


def test_parallel_bearings_fall_back_to_zone_ahead_of_the_first():
    result = locate_fire([
        Sighting(*ORIGIN, 90),
        Sighting(*offset(*ORIGIN, 0, 2000), 90),
    ])
    assert result.kind == "zone"
    assert result.radius_m == 3000
    assert distance_m(result.lat, result.lon, *offset(*ORIGIN, 3000, 0)) < 10


def test_nearly_parallel_bearings_are_not_a_crossing():
    # 5 degrees apart: the lines do meet ahead of both callers, but too shallow to trust.
    result = locate_fire([
        Sighting(*ORIGIN, 0),
        Sighting(*offset(*ORIGIN, 2000, 0), 355),
    ])
    assert result.kind == "zone"
    assert result.radius_m == 3000


def test_bearings_15_degrees_apart_are_a_crossing():
    result = locate_fire([
        Sighting(*ORIGIN, 0),
        Sighting(*offset(*ORIGIN, 2000, 0), 345),
    ])
    assert result.kind == "point"
    assert result.radius_m == 0


def test_crossing_behind_a_caller_is_not_valid():
    # The lines meet 2 km south of the first caller, who looks north.
    first = Sighting(*ORIGIN, 0)
    second = Sighting(*offset(*ORIGIN, -2000, -2000), 90)
    result = locate_fire([first, second])
    assert result.kind == "zone"
    assert result.radius_m == 3000
    assert distance_m(result.lat, result.lon, *offset(*ORIGIN, 0, 3000)) < 10


def test_crossing_more_than_15_km_from_a_caller_is_not_valid():
    # The lines meet 16 km north of the first caller.
    first = Sighting(*ORIGIN, 0)
    second = Sighting(*offset(*ORIGIN, -10000, 16000), 90)
    result = locate_fire([first, second])
    assert result.kind == "zone"
    assert result.radius_m == 3000


def test_crossing_14_km_from_a_caller_is_valid():
    first = Sighting(*ORIGIN, 0)
    second = Sighting(*offset(*ORIGIN, -10000, 14000), 90)
    result = locate_fire([first, second])
    assert result.kind == "point"
    assert distance_m(result.lat, result.lon, *offset(*ORIGIN, 0, 14000)) < 20


def test_empty_list_is_an_error():
    with pytest.raises(ValueError):
        locate_fire([])


# --- How far a line of sight passes from a point (call grouping) ---

from app.triangulation import sight_offset_m  # noqa: E402


def test_offset_of_point_ahead_on_the_line_is_zero():
    assert sight_offset_m(Sighting(41.0, -1.3, 90), 41.0, -1.25) == pytest.approx(0, abs=1)


def test_offset_is_perpendicular_distance_for_a_point_ahead():
    # 1 km north of a line looking east
    offset = sight_offset_m(Sighting(41.0, -1.3, 90), 41.0 + 1000 / 111_195, -1.25)
    assert offset == pytest.approx(1000, rel=0.01)


def test_offset_of_point_behind_is_distance_to_caller():
    offset = sight_offset_m(Sighting(41.0, -1.3, 90), 41.0, -1.3 - 2000 / (111_195 * math.cos(math.radians(41))))
    assert offset == pytest.approx(2000, rel=0.01)
