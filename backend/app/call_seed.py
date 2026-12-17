"""Turn the scripted calls (data/calls.json) into calls for one test load.

The spacing between calls is kept and the last one lands at the time of the load. Codes get the
day and minute of the load (C01-1712-1830): the script id is always the part before the first "-".
Positions are the script's, unchanged.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.data_source import DATA_DIR

MADRID = ZoneInfo("Europe/Madrid")


def now() -> datetime:
    """The load's time; a function so tests can fix it."""
    return datetime.now(MADRID)


def load_script(path: Path = DATA_DIR / "calls.json") -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["calls"]


def _seconds(clock: str) -> int:
    hours, minutes, seconds = map(int, clock.split(":"))
    return hours * 3600 + minutes * 60 + seconds


def build_seed(script: list[dict], at: datetime) -> list[dict]:
    last = max(_seconds(row["time"]) for row in script)
    suffix = at.astimezone(MADRID).strftime("%d%m-%H%M")
    return [{"code": f"{row['id']}-{suffix}",
             "received_at": at - timedelta(seconds=last - _seconds(row["time"])),
             "text": row["text"], "caller_lat": row["caller_lat"], "caller_lon": row["caller_lon"]}
            for row in script]
