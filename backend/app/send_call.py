"""Send simulated calls to the centre, the way they would arrive. SIMULATION.

Calls are anonymous and always fictitious: no user logs in, and audit_log records the author as
"simulador". They are written through the data source, so the backend must use the shared database
(DATA_SOURCE=db in .env, like create_users.py). Positions come from the gazetteer, never typed in.

From backend/:
    python -m app.send_call una "Veo humo detrás de la ermita" --lugar "Ermita de Santa Bárbara" --municipio Báguena
    python -m app.send_call una "Huele a humo y no sé de dónde viene"        (no --lugar: the call is unlocated)
    python -m app.send_call guion --velocidad 10    (the 20 calls of data/calls.json, live, 10 times faster)
"""

import argparse
import csv
import json
import sys
import time
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from app.calls import NewCall
from app.data_source import DATA_DIR, Conflict, CsvSource, get_source

AUTHOR = "simulador"  # calls come from anonymous callers, never from a user of the app
MADRID = ZoneInfo("Europe/Madrid")


class SendError(Exception):
    """The call cannot be sent (unknown place, invalid data, repeated code). Message in Spanish."""


def _plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold().strip()


def find_place(name: str, municipality: str | None = None) -> dict:
    """The one gazetteer row with that name (and municipality). Several or none: SendError."""
    with open(DATA_DIR / "gazetteer.csv", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if _plain(r["name"]) == _plain(name)
                and (municipality is None or _plain(r["municipality"]) == _plain(municipality))]
    if not rows:
        where = f" en {municipality}" if municipality else ""
        raise SendError(f"«{name}»{where} no está en el nomenclátor. Revisa el nombre o envía la llamada sin --lugar.")
    if len(rows) > 1:
        towns = sorted({r["municipality"] for r in rows})
        if len(towns) > 1:
            raise SendError(f"Hay {len(rows)} lugares llamados «{name}». Indica uno con --municipio: "
                             + ", ".join(towns) + ".")
        raise SendError(f"Hay {len(rows)} lugares llamados «{name}» en {towns[0]}; el nomenclátor no los distingue.")
    row = rows[0]
    return {"name": row["name"], "municipality": row["municipality"], "lat": float(row["lat"]), "lon": float(row["lon"])}


def one_call(text: str, place: dict | None, code: str) -> dict:
    """A call as POST /api/calls takes it. No time: it is stamped when it is stored."""
    body = {"code": code, "text": text}
    if place:
        body |= {"caller_lat": place["lat"], "caller_lon": place["lon"]}
    return body


def _seconds(clock: str) -> int:
    hours, minutes, seconds = map(int, clock.split(":"))
    return hours * 3600 + minutes * 60 + seconds


def replay_plan(speed: float, suffix: str) -> list[tuple[float, dict]]:
    """(seconds to wait before sending, body) for each scripted call, keeping their spacing / speed.

    Codes are C01-<suffix>: the script id stays before the first "-", as app.evaluation expects.
    """
    script = json.loads((DATA_DIR / "calls.json").read_text(encoding="utf-8"))["calls"]
    plan, previous = [], _seconds(script[0]["time"])
    for row in script:
        wait = (_seconds(row["time"]) - previous) / speed
        previous = _seconds(row["time"])
        plan.append((wait, {"code": f"{row['id']}-{suffix}", "text": row["text"],
                            "caller_lat": row["caller_lat"], "caller_lon": row["caller_lon"]}))
    return plan


def _shared_source():
    """The database the backend uses. An in-memory CSV source would vanish with this process."""
    source = get_source()
    if isinstance(source, CsvSource):
        raise SendError("Este script escribe en la base compartida: pon DATA_SOURCE=db en el .env. "
                        "Con los CSV, cada proceso tiene sus propios datos en memoria y el backend no vería la llamada.")
    return source


def store(source, body: dict) -> dict:
    """Validate like the API (NewCall) and store with the simulator as author."""
    try:
        call = NewCall(**body)
    except ValidationError as error:
        fields = sorted({str(e["loc"][-1]) for e in error.errors() if e.get("loc")})
        raise SendError("Datos no válidos: " + ", ".join(fields) + ".") from error
    fields = {"code": call.code, "text": call.text, "caller_lat": call.caller_lat, "caller_lon": call.caller_lon,
              "received_at": datetime.now(MADRID)}
    try:
        return source.create_call(fields, AUTHOR)
    except Conflict as error:
        raise SendError(f"Ya existe una llamada con el código {call.code}.") from error


def main(argv: list[str] | None = None, source=None) -> int:
    """source: only for tests; the script itself uses the shared database."""
    parser = argparse.ArgumentParser(prog="python -m app.send_call", description="Envía llamadas simuladas y anónimas.")
    modes = parser.add_subparsers(dest="mode", required=True)
    one = modes.add_parser("una", help="una llamada inventada")
    one.add_argument("texto", help="lo que dice quien llama")
    one.add_argument("--lugar", help="dónde está quien llama, como en el nomenclátor")
    one.add_argument("--municipio", help="municipio del lugar, si hay varios con el mismo nombre")
    one.add_argument("--codigo", help="código de la llamada (por defecto, L + fecha y hora)")
    replay = modes.add_parser("guion", help="las 20 llamadas de data/calls.json, en directo")
    replay.add_argument("--velocidad", type=float, default=1.0, help="10 = diez veces más rápido")
    args = parser.parse_args(argv)
    if args.mode == "guion" and args.velocidad <= 0:
        parser.error("--velocidad debe ser mayor que 0")

    try:
        place = find_place(args.lugar, args.municipio) if args.mode == "una" and args.lugar else None
        source = source or _shared_source()
        stamp = datetime.now().strftime("%d%m-%H%M%S")
        if args.mode == "una":
            call = store(source, one_call(args.texto, place, args.codigo or f"L{stamp}"))
            where = f"{place['name']} ({place['municipality']})" if place else "sin situar"
            print(f"Enviada {call['code']} (id {call['id']}), {where}: «{call['text']}»")
        else:
            plan = replay_plan(args.velocidad, stamp)
            for number, (wait, body) in enumerate(plan, 1):
                time.sleep(wait)
                call = store(source, body)
                print(f"{number:>2}/{len(plan)} {call['code']} «{call['text'][:60]}»")
    except SendError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
