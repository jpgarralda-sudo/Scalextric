"""send_call: place lookup, call bodies and the live replay schedule. No network."""

import pytest

from app.send_call import SendError, find_place, one_call, replay_plan


def test_place_in_one_municipality_is_found():
    place = find_place("Ermita de los Dolores", "Báguena")
    assert (place["lat"], place["lon"]) == (41.043518, -1.357178)


def test_place_ignores_accents_and_case():
    assert find_place("ermita de santa barbara", "baguena")["municipality"] == "Báguena"


def test_ambiguous_place_lists_the_municipalities():
    with pytest.raises(SendError) as error:
        find_place("Ermita de Santa Bárbara")
    message = str(error.value)
    assert "--municipio" in message and "Báguena" in message and "Lanzuela" in message


def test_ambiguous_inside_one_municipality_says_so():
    with pytest.raises(SendError) as error:
        find_place("Ermita de Santa Bárbara", "Calamocha")
    assert "3 lugares" in str(error.value)


def test_unknown_place_is_an_error():
    with pytest.raises(SendError) as error:
        find_place("Mordor")
    assert "nomenclátor" in str(error.value)


def test_one_call_with_place_has_its_position():
    body = one_call("Veo humo", find_place("Ermita de los Dolores", "Báguena"), "L-TEST")
    assert body == {"code": "L-TEST", "text": "Veo humo", "caller_lat": 41.043518, "caller_lon": -1.357178}


def test_one_call_without_place_is_unlocated():
    assert one_call("Huele a humo", None, "L-TEST") == {"code": "L-TEST", "text": "Huele a humo"}


def test_replay_keeps_spacing_divided_by_speed_and_unique_codes():
    plan = replay_plan(speed=10, suffix="1712-183000")
    assert len(plan) == 20
    waits = [wait for wait, _ in plan]
    assert waits[0] == 0 and waits[1] == pytest.approx(3.5)  # 17:02:10 -> 17:02:45 is 35 s
    assert all(w >= 0 for w in waits)
    first = plan[0][1]
    assert first["code"] == "C01-1712-183000" and "time" not in first  # the server stamps the arrival time
    assert len({body["code"] for _, body in plan}) == 20
