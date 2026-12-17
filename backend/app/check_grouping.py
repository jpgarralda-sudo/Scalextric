"""Manual check: group the 20 scripted calls with the real Claude. python -m app.check_grouping

Works on an in-memory CsvSource: writes nothing to disk or to the database. The answers
(data/calls_answers.json) are only read here to score the result; they never reach Claude.
"""

import json
from datetime import datetime, time
from zoneinfo import ZoneInfo

from app.call_grouping import GroupingError, _km, group_call
from app.claude_client import get_client
from app.data_source import DATA_DIR, CsvSource
from app.evaluation import DEFAULT_ANSWERS_PATH, evaluate, format_report

MADRID = ZoneInfo("Europe/Madrid")


def main() -> None:
    script = json.loads((DATA_DIR / "calls.json").read_text(encoding="utf-8"))["calls"]
    answers = json.loads(DEFAULT_ANSWERS_PATH.read_text(encoding="utf-8"))
    source, client, today = CsvSource(), get_client(), datetime.now(MADRID).date()
    ids = {}
    for row in script:
        received = datetime.combine(today, time.fromisoformat(row["time"]), MADRID)
        call = source.create_call({"code": row["id"], "received_at": received, "text": row["text"],
                                   "caller_lat": row["caller_lat"], "caller_lon": row["caller_lon"]}, "check")
        ids[row["id"]] = call["id"]

    predicted = {}
    for script_id, call_id in ids.items():
        try:
            call = group_call(source, call_id, "check", client=client)
        except GroupingError as error:
            print(f"{script_id}  SIN AGRUPAR  {error}")
            predicted[script_id] = None
            continue
        predicted[script_id] = str(call["incident_id"])
        print(f"{script_id}  INC-{call['incident_id']:04d}  {call['extraction']['direction']:<7} {call['grouping_reason']}")

    print()
    print(format_report(evaluate(predicted, answers)))
    print("\nPosición estimada de cada incendio frente al foco real más cercano:")
    fires = [(f["id"], (f["lat"], f["lon"])) for f in answers["incidents"]]
    for incident in source.list_incidents():
        if incident["event_type"] != "fire":
            continue
        if incident["lat"] is None:
            print(f"  INC-{incident['id']:04d}: sin situar")
            continue
        real, km = min(((f, _km((incident["lat"], incident["lon"]), point)) for f, point in fires), key=lambda x: x[1])
        shape = "punto" if incident["radius_m"] == 0 else f"zona de {incident['radius_m']:.0f} m"
        print(f"  INC-{incident['id']:04d}: {shape}, a {km:.2f} km de {real}")


if __name__ == "__main__":
    main()
