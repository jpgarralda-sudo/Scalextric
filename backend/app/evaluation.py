"""Measure how well calls were grouped against the scripted answers.

Standard library only. The correct answers live in data/calls_answers.json and are
never sent to the AI: this module is only for scoring its output.

Input: a JSON object saying which group each call went to, for example
    {"C01": "1", "C02": "1", "C04": "2", "C18": null}
where null means the call was left ungrouped.

Usage, from backend/:
    python -m app.evaluation predicted.json

Only calls of type "fire" count for the three main problems. Road closures are
reported apart, when they end up inside a group that holds fire calls.
"""

import argparse
import json
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_ANSWERS_PATH = Path(__file__).resolve().parents[2] / "data" / "calls_answers.json"


class EvaluationError(ValueError):
    """The predicted grouping cannot be compared with the answers. The message is in Spanish."""


@dataclass
class Report:
    # group -> real fire -> calls of that fire inside the group (groups that mix real fires)
    merged_groups: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    # real fire -> group -> calls of that fire inside the group (fires spread over several groups)
    split_fires: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    # fire calls left without a group
    ungrouped_fires: list[str] = field(default_factory=list)
    # road closure call -> group, for closures placed in a group that holds fire calls
    road_closures_in_fire_groups: dict[str, str] = field(default_factory=dict)

    @property
    def is_perfect(self) -> bool:
        return not (
            self.merged_groups
            or self.split_fires
            or self.ungrouped_fires
            or self.road_closures_in_fire_groups
        )


def _check_input(predicted, truth: dict[str, dict]) -> None:
    if not isinstance(predicted, dict):
        raise EvaluationError('El fichero debe ser un objeto JSON del tipo {"C01": "1", "C02": null}.')

    problems = []
    unknown = sorted(set(predicted) - set(truth))
    missing = sorted(set(truth) - set(predicted))
    if unknown:
        problems.append("Llamadas que no existen en el guion: " + ", ".join(unknown) + ".")
    if missing:
        problems.append("Llamadas que faltan en el fichero: " + ", ".join(missing) + ".")
    bad_values = sorted(
        call
        for call, group in predicted.items()
        if group is not None and (isinstance(group, bool) or not isinstance(group, (str, int)))
    )
    if bad_values:
        problems.append(
            "El grupo debe ser un texto, un número o null en las llamadas: " + ", ".join(bad_values) + "."
        )
    if problems:
        raise EvaluationError(" ".join(problems))


def evaluate(predicted: dict, answers_data: dict) -> Report:
    truth = {answer["call_id"]: answer for answer in answers_data["answers"]}
    _check_input(predicted, truth)

    fire_of: dict[str, str] = {}  # fire call -> real fire id
    for call, answer in truth.items():
        if answer["type"] == "fire":
            if not answer.get("incident_id"):
                raise EvaluationError(f"La respuesta correcta de la llamada {call} no indica el foco.")
            fire_of[call] = answer["incident_id"]

    members: dict[str, list[str]] = defaultdict(list)  # group -> calls (fire or closure)
    for call in sorted(predicted):
        if predicted[call] is not None:
            members[str(predicted[call])].append(call)

    report = Report()
    report.ungrouped_fires = [call for call in sorted(fire_of) if predicted[call] is None]

    fires_by_group: dict[str, dict[str, list[str]]] = {}
    groups_by_fire: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for group, calls in sorted(members.items()):
        fires_here: dict[str, list[str]] = defaultdict(list)
        for call in calls:
            if call in fire_of:
                fires_here[fire_of[call]].append(call)
                groups_by_fire[fire_of[call]][group].append(call)
        if fires_here:
            fires_by_group[group] = dict(sorted(fires_here.items()))

    for group, fires in fires_by_group.items():
        if len(fires) > 1:
            report.merged_groups[group] = fires
    for fire, groups in sorted(groups_by_fire.items()):
        if len(groups) > 1:
            report.split_fires[fire] = dict(sorted(groups.items()))

    for group in fires_by_group:
        for call in members[group]:
            if call not in fire_of:
                report.road_closures_in_fire_groups[call] = group
    return report


def _calls(calls: list[str]) -> str:
    return ", ".join(calls)


def format_report(report: Report) -> str:
    lines = ["INFORME DE AGRUPACIÓN (solo cuentan las llamadas de fuego)", ""]

    lines.append(f"1. Grupos que juntan fuegos distintos (el error más grave): {len(report.merged_groups)}")
    for group, fires in report.merged_groups.items():
        detail = "; ".join(f"{fire} ({_calls(calls)})" for fire, calls in fires.items())
        lines.append(f"   - Grupo {group}: {detail}")

    lines.append("")
    lines.append(f"2. Fuegos repartidos en varios grupos: {len(report.split_fires)}")
    for fire, groups in report.split_fires.items():
        detail = "; ".join(f"grupo {group} ({_calls(calls)})" for group, calls in groups.items())
        lines.append(f"   - Fuego {fire}: {detail}")

    lines.append("")
    lines.append(f"3. Llamadas de fuego sin agrupar (no cuentan como grupo): {len(report.ungrouped_fires)}")
    if report.ungrouped_fires:
        lines.append(f"   - {_calls(report.ungrouped_fires)}")

    lines.append("")
    count = len(report.road_closures_in_fire_groups)
    lines.append(f"Aparte: cortes de carretera metidos en un grupo de fuego: {count}")
    for call, group in report.road_closures_in_fire_groups.items():
        lines.append(f"   - {call} está en el grupo {group}")

    lines.append("")
    if report.is_perfect:
        lines.append("Resultado: agrupación perfecta, ningún problema.")
    else:
        lines.append("Resultado: hay problemas, revisa los apartados de arriba.")
    return "\n".join(lines)


def _load_json(path: Path, what: str):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise EvaluationError(f"No se encuentra {what}: {path}") from None
    except json.JSONDecodeError as error:
        raise EvaluationError(f"{what.capitalize()} no es un JSON válido ({path}): {error}") from None


def main(argv: list[str] | None = None, answers_path: Path = DEFAULT_ANSWERS_PATH) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.evaluation",
        description="Mide la agrupación de llamadas contra el guion.",
    )
    parser.add_argument("predicted", type=Path, help='JSON con el grupo de cada llamada, p. ej. {"C01": "1", "C18": null}')
    args = parser.parse_args(argv)

    try:
        predicted = _load_json(args.predicted, "el fichero de agrupación")
        answers = _load_json(answers_path, "el fichero de respuestas")
        report = evaluate(predicted, answers)
    except EvaluationError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    print(format_report(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
