"""Phase A: group incoming calls automatically, every 20 seconds, with the same step as the button.

Calls can arrive by any route (send_call script, the web, the scripted load), so the backend looks
for ungrouped calls instead of waiting to be told. Switched on with AUTO_GROUP=on in .env.
If the AI fails on a call it stays ungrouped and is not retried, so the API key is not spent in a
loop: a person groups it by hand or with "Analizar llamadas". The other calls keep coming in.
"""

import logging
import os
import threading

from dotenv import load_dotenv

from app.call_grouping import GroupingError, group_call
from app.data_source import ENV_FILE, Conflict, get_source

INTERVAL_SECONDS = 20
log = logging.getLogger(__name__)


def enabled() -> bool:
    load_dotenv(ENV_FILE, encoding="utf-8-sig")
    return os.environ.get("AUTO_GROUP", "").strip().lower() == "on"


def run_once(source, failed: set[int], client=None) -> int:
    """Group the pending calls of the last 24 hours, oldest first. Returns how many were grouped."""
    pending = sorted((c for c in source.list_calls() if c["incident_id"] is None and c["id"] not in failed),
                     key=lambda c: (c["received_at"], c["id"]))
    grouped = 0
    for call in pending:
        try:
            group_call(source, call["id"], "auto", client=client)
            grouped += 1
        except GroupingError:
            failed.add(call["id"])  # logged in audit_log by group_call; left for a person
        except Conflict:
            pass  # someone grouped it meanwhile (button or by hand)
    return grouped


def start(source_factory=get_source, interval: float = INTERVAL_SECONDS) -> threading.Event:
    """Run run_once every `interval` seconds in a background thread until the returned event is set.

    shortcut: one backend process only; with several workers each would run its own loop. Use one
    worker, or move this to a separate process, before scaling out.
    """
    stop = threading.Event()
    failed: set[int] = set()

    def loop() -> None:
        while not stop.wait(interval):
            try:
                count = run_once(source_factory(), failed)
                if count:
                    log.info("auto grouping: %d call(s) grouped", count)
            except Exception:  # a database or network hiccup must not end phase A
                log.exception("auto grouping round failed; trying again in %s s", interval)

    threading.Thread(target=loop, name="auto-grouping", daemon=True).start()
    return stop
