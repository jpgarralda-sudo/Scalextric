"""Manual check: extract the 20 simulated calls with the real Claude. python -m app.check_extraction

Reads only data/calls.json (never calls_answers.json). Writes nothing.
"""

import json
from pathlib import Path

from app.call_extraction import extract_call
from app.claude_client import get_client

CALLS_FILE = Path(__file__).resolve().parents[2] / "data" / "calls.json"
ROW = "{:<4} {:<26} {:<22} {:<7} {:>6}  {:<5} {:<22} {}"


def main() -> None:
    calls = json.loads(CALLS_FILE.read_text(encoding="utf-8"))["calls"]
    client = get_client()
    print(ROW.format("ID", "Lugar (quien llama)", "Otro lugar", "Dir.", "Grados", "Oídas", "Se ve", "Peligro"))
    valid = 0
    for call in calls:
        try:
            r = extract_call(call["text"], client=client)
        except Exception as e:  # one failed call must not stop the others
            print(f"{call['id']:<4} ERROR: {type(e).__name__}: {e}")
            continue
        valid += 1
        print(ROW.format(call["id"], r.caller_place or "-", r.target_place or "-", r.direction,
                         "-" if r.bearing is None else r.bearing, "sí" if r.secondhand else "no",
                         ", ".join(r.observed) or "-", ", ".join(r.danger) or "-"))
    print(f"\nVálidas: {valid}/{len(calls)}")


if __name__ == "__main__":
    main()
