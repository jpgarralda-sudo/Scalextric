"""Automatic grouping (phase A): the background loop. Claude is replaced; in memory only."""

import threading
from datetime import datetime, timedelta, timezone

import pytest

from app import auto_grouping, call_grouping
from app.call_grouping import GroupingError
from app.data_source import Conflict, CsvSource


@pytest.fixture
def source():
    source = CsvSource()
    now = datetime.now(timezone.utc)
    for number, minutes_ago in ((1, 5), (2, 3), (3, 1)):
        source.create_call({"code": f"C0{number}", "received_at": now - timedelta(minutes=minutes_ago),
                            "text": f"Llamada {number}", "caller_lat": None, "caller_lon": None}, "simulador")
    return source


def fake_group(order: list[int], fail: set[int] = frozenset(), conflict: set[int] = frozenset()):
    def group(source, call_id, requested_by, client=None):
        assert requested_by == "auto"
        order.append(call_id)
        if call_id in fail:
            raise GroupingError("Claude did not answer")
        if call_id in conflict:
            raise Conflict("call_already_grouped")
        return source.set_call_incident(call_id, 99, "x", "ai", "call.grouped")
    return group


def test_groups_pending_calls_oldest_first(source, monkeypatch):
    order = []
    monkeypatch.setattr(auto_grouping, "group_call", fake_group(order))
    assert auto_grouping.run_once(source, set()) == 3
    assert order == [1, 2, 3]


def test_failed_call_is_not_retried(source, monkeypatch):
    order, failed = [], set()
    monkeypatch.setattr(auto_grouping, "group_call", fake_group(order, fail={2}))
    assert auto_grouping.run_once(source, failed) == 2
    assert failed == {2}
    order.clear()
    assert auto_grouping.run_once(source, failed) == 0
    assert order == []  # call 2 is left for the button or for a person


def test_call_grouped_meanwhile_is_ignored(source, monkeypatch):
    order = []
    monkeypatch.setattr(auto_grouping, "group_call", fake_group(order, conflict={1}))
    assert auto_grouping.run_once(source, set()) == 2
    assert order == [1, 2, 3]


def test_nothing_pending_asks_nothing(source, monkeypatch):
    for call in source.list_calls():
        source.set_call_incident(call["id"], 99, "x", "ai", "call.grouped")
    monkeypatch.setattr(auto_grouping, "group_call", lambda *a, **k: pytest.fail("Claude must not be asked"))
    assert auto_grouping.run_once(source, set()) == 0


@pytest.mark.parametrize("value, expected", [("on", True), (" ON ", True), ("off", False), ("", False)])
def test_enabled_reads_the_switch(monkeypatch, value, expected):
    monkeypatch.setenv("AUTO_GROUP", value)
    assert auto_grouping.enabled() is expected


def test_loop_survives_an_unexpected_error_and_stops(source, monkeypatch):
    rounds = []
    two_rounds = threading.Event()

    def flaky(src, failed, client=None):
        rounds.append(1)
        if len(rounds) == 1:
            raise RuntimeError("database down")
        two_rounds.set()
        return 0

    monkeypatch.setattr(auto_grouping, "run_once", flaky)
    stop = auto_grouping.start(lambda: source, interval=0.01)
    assert two_rounds.wait(2)  # the error in the first round did not kill the loop
    stop.set()


def test_real_step_is_used(source, monkeypatch):
    # run_once goes through call_grouping.group_call, so phase A behaves exactly like the button
    assert auto_grouping.group_call is call_grouping.group_call
