"""Send simulated calls to the running API, the way calls would arrive at the centre. SIMULATION.

Calls are always fictitious. Positions come from the gazetteer (data/gazetteer.csv), never typed in.

From backend/, with the API running:
    python -m app.send_call una "Veo humo detrás de la ermita" --lugar "Ermita de Santa Bárbara" --municipio Báguena
    python -m app.send_call una "Huele a humo y no sé de dónde viene"        (no --lugar: the call is unlocated)
    python -m app.send_call guion --velocidad 10    (the 20 calls of data/calls.json, live, 10 times faster)

Logs in as --usuario (or SIM_USER); the password comes from SIM_PASSWORD or is asked for.
"""

import argparse
import csv
import getpass
import json
import os
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime
from http.cookiejar import CookieJar

from app.data_source import DATA_DIR


class SendError(Exception):
    """The call cannot be sent (unknown place, login refused, API error). Message in Spanish."""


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
    """POST /api/calls body. No time: the server stamps when it arrives."""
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


class Api:
    """The API over HTTP, keeping the session cookie like the browser does."""

    def __init__(self, url: str):
        self.url = url.rstrip("/")
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

    def post(self, path: str, body: dict) -> dict:
        request = urllib.request.Request(self.url + path, data=json.dumps(body).encode("utf-8"), method="POST",
                                         headers={"Content-Type": "application/json"})
        try:
            with self.opener.open(request, timeout=30) as response:
                return json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            detail = json.loads(error.read() or b"{}").get("detail", {})
            message = detail.get("message") if isinstance(detail, dict) else None
            raise SendError(message or f"Error del servidor ({error.code}).") from error
        except urllib.error.URLError as error:
            raise SendError(f"No se puede conectar con {self.url}. ¿Está el backend en marcha?") from error


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.send_call", description="Envía llamadas simuladas a la API.")
    parser.add_argument("--url", default="http://127.0.0.1:8001", help="dirección del backend")
    parser.add_argument("--usuario", default=os.environ.get("SIM_USER"), help="usuario (o SIM_USER)")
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
        if not args.usuario:
            raise SendError("Falta el usuario: usa --usuario o la variable SIM_USER.")
        password = os.environ.get("SIM_PASSWORD") or getpass.getpass(f"Contraseña de {args.usuario}: ")
        api = Api(args.url)
        api.post("/api/auth/login", {"username": args.usuario, "password": password})
        stamp = datetime.now().strftime("%d%m-%H%M%S")
        if args.mode == "una":
            call = api.post("/api/calls", one_call(args.texto, place, args.codigo or f"L{stamp}"))
            where = f"{place['name']} ({place['municipality']})" if place else "sin situar"
            print(f"Enviada {call['code']} (id {call['id']}), {where}: «{call['text']}»")
        else:
            plan = replay_plan(args.velocidad, stamp)
            for number, (wait, body) in enumerate(plan, 1):
                time.sleep(wait)
                call = api.post("/api/calls", body)
                print(f"{number:>2}/{len(plan)} {call['code']} «{call['text'][:60]}»")
    except SendError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
