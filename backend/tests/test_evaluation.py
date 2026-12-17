import json

import pytest

from app.evaluation import DEFAULT_ANSWERS_PATH, EvaluationError, evaluate, format_report, main

# Small script: fire F1 = C01, C02; fire F2 = C03, C04; C05 is a road closure.
ANSWERS = {
    "answers": [
        {"call_id": "C01", "type": "fire", "incident_id": "F1"},
        {"call_id": "C02", "type": "fire", "incident_id": "F1"},
        {"call_id": "C03", "type": "fire", "incident_id": "F2"},
        {"call_id": "C04", "type": "fire", "incident_id": "F2"},
        {"call_id": "C05", "type": "road_closure", "is_real": False},
    ]
}

PERFECT = {"C01": "1", "C02": "1", "C03": "2", "C04": "2", "C05": None}


def predicted(**changes):
    return {**PERFECT, **changes}


def test_perfect_grouping_has_no_problems():
    report = evaluate(PERFECT, ANSWERS)
    assert report.is_perfect
    assert report.merged_groups == {}
    assert report.split_fires == {}
    assert report.ungrouped_fires == []
    assert report.road_closures_in_fire_groups == {}


def test_two_fires_in_one_group_are_reported_as_merged():
    report = evaluate({"C01": "1", "C02": "1", "C03": "1", "C04": "1", "C05": None}, ANSWERS)
    assert report.merged_groups == {"1": {"F1": ["C01", "C02"], "F2": ["C03", "C04"]}}
    assert report.split_fires == {}
    assert not report.is_perfect


def test_one_fire_in_two_groups_is_reported_as_split():
    report = evaluate(predicted(C02="3"), ANSWERS)
    assert report.split_fires == {"F1": {"1": ["C01"], "3": ["C02"]}}
    assert report.merged_groups == {}
    assert not report.is_perfect


def test_ungrouped_fire_calls_are_listed_and_do_not_count_as_a_group():
    report = evaluate(predicted(C01=None, C04=None), ANSWERS)
    assert report.ungrouped_fires == ["C01", "C04"]
    assert report.split_fires == {}
    assert report.merged_groups == {}


def test_all_calls_ungrouped_is_not_a_merge_nor_a_split():
    report = evaluate({call: None for call in PERFECT}, ANSWERS)
    assert report.ungrouped_fires == ["C01", "C02", "C03", "C04"]
    assert report.merged_groups == {}
    assert report.split_fires == {}


def test_road_closure_inside_a_fire_group_is_reported_apart():
    report = evaluate(predicted(C05="2"), ANSWERS)
    assert report.road_closures_in_fire_groups == {"C05": "2"}
    assert report.merged_groups == {}  # the closure does not make the group merge fires
    assert report.split_fires == {}


def test_road_closure_in_a_group_of_only_closures_is_not_reported():
    answers = {"answers": [*ANSWERS["answers"], {"call_id": "C06", "type": "road_closure", "is_real": True}]}
    report = evaluate({**PERFECT, "C05": "9", "C06": "9"}, answers)
    assert report.road_closures_in_fire_groups == {}


def test_unknown_call_is_an_error_naming_it():
    with pytest.raises(EvaluationError, match="C99"):
        evaluate({**PERFECT, "C99": "1"}, ANSWERS)


def test_missing_call_is_an_error_naming_it():
    incomplete = {k: v for k, v in PERFECT.items() if k != "C03"}
    with pytest.raises(EvaluationError, match="C03"):
        evaluate(incomplete, ANSWERS)


def test_unknown_and_missing_calls_are_all_named_in_one_error():
    with pytest.raises(EvaluationError) as error:
        evaluate({"C01": "1", "C99": "1", "C98": None}, ANSWERS)
    message = str(error.value)
    for call in ("C98", "C99", "C02", "C03", "C04", "C05"):
        assert call in message


def test_group_must_be_text_number_or_null():
    with pytest.raises(EvaluationError, match="C01"):
        evaluate(predicted(C01=["1"]), ANSWERS)


def test_report_text_is_in_spanish_and_names_the_calls():
    report = evaluate(
        {"C01": "1", "C02": "3", "C03": "1", "C04": None, "C05": "1"},
        ANSWERS,
    )
    text = format_report(report)
    assert "juntan fuegos distintos" in text
    assert "repartidos" in text
    assert "sin agrupar" in text
    assert "carretera" in text
    for call in ("C01", "C02", "C03", "C04", "C05"):
        assert call in text


def test_report_of_a_perfect_grouping_says_so():
    assert "ningún problema" in format_report(evaluate(PERFECT, ANSWERS)).lower()


def test_real_answers_file_accepts_its_own_perfect_grouping():
    data = json.loads(DEFAULT_ANSWERS_PATH.read_text(encoding="utf-8"))
    by_incident = {a["call_id"]: a.get("incident_id") for a in data["answers"]}
    assert len(by_incident) == 20
    assert evaluate(by_incident, data).is_perfect  # road closures have no incident: null


def test_command_line_prints_the_report(tmp_path, capsys):
    answers_file = tmp_path / "answers.json"
    answers_file.write_text(json.dumps(ANSWERS), encoding="utf-8")
    predicted_file = tmp_path / "predicted.json"
    predicted_file.write_text(json.dumps(predicted(C02="3")), encoding="utf-8")
    assert main([str(predicted_file)], answers_path=answers_file) == 0
    assert "F1" in capsys.readouterr().out


def test_command_line_shows_a_clear_error_and_fails(tmp_path, capsys):
    answers_file = tmp_path / "answers.json"
    answers_file.write_text(json.dumps(ANSWERS), encoding="utf-8")
    predicted_file = tmp_path / "predicted.json"
    predicted_file.write_text(json.dumps({"C99": "1"}), encoding="utf-8")
    assert main([str(predicted_file)], answers_path=answers_file) == 2
    assert "C99" in capsys.readouterr().err


def test_command_line_reports_a_missing_file(tmp_path, capsys):
    assert main([str(tmp_path / "nope.json")], answers_path=tmp_path / "answers.json") == 2
    assert "nope.json" in capsys.readouterr().err
