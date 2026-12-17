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


# --- Anonymous calls: written through the data source, author "simulador", no login ---

from app import send_call  # noqa: E402
from app.data_source import CsvSource  # noqa: E402


@pytest.fixture
def source():
    return CsvSource()


def run(source, *args) -> int:
    return send_call.main(list(args), source=source)


def test_one_call_is_stored_with_simulator_as_author(source, capsys):
    assert run(source, "una", "Veo humo detrás de la ermita", "--lugar", "Ermita de Santa Bárbara",
               "--municipio", "Báguena", "--codigo", "L-1") == 0
    call = source.list_calls()[0]
    assert (call["code"], call["caller_lat"], call["caller_lon"]) == ("L-1", 41.029724, -1.38031)
    entry = source.list_audit()[0]
    assert (entry["action"], entry["actor"]) == ("call.received", "simulador")
    assert "Enviada L-1" in capsys.readouterr().out


def test_unlocated_call_is_stored(source):
    assert run(source, "una", "Huele a humo", "--codigo", "L-2") == 0
    assert source.list_calls()[0]["caller_lat"] is None


def test_repeated_code_is_an_error(source, capsys):
    run(source, "una", "Primera", "--codigo", "L-3")
    assert run(source, "una", "Segunda", "--codigo", "L-3") == 1
    assert "Ya existe una llamada con el código L-3" in capsys.readouterr().err
    assert len(source.list_calls()) == 1


def test_blank_text_is_rejected_like_the_api(source, capsys):
    assert run(source, "una", "   ", "--codigo", "L-4") == 1
    assert "text" in capsys.readouterr().err
    assert source.list_calls() == []


def test_replay_sends_the_twenty_calls_as_simulator(source, monkeypatch):
    monkeypatch.setattr(send_call.time, "sleep", lambda seconds: None)
    assert run(source, "guion", "--velocidad", "10") == 0
    assert len(source.list_calls()) == 20
    assert {e["actor"] for e in source.list_audit()} == {"simulador"}


def test_in_memory_csv_source_is_refused(monkeypatch, capsys):
    monkeypatch.setenv("DATA_SOURCE", "csv")
    send_call.get_source.cache_clear()  # the source is cached per process
    assert send_call.main(["una", "Humo", "--codigo", "L-5"]) == 1
    assert "DATA_SOURCE=db" in capsys.readouterr().err
