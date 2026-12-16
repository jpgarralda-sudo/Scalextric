"""Create the schema if missing and load the starting data from data/ (T13).

Run from backend/:  python load_db.py
Uses DATABASE_URL from the .env file. Refuses to load into a database that
already has data, so it never duplicates or overwrites anything.
Rows are inserted in file order, so ids match CsvSource (DATA_SOURCE=csv).
"""

import os
import sys

import psycopg
from dotenv import load_dotenv

from app.data_source import DATA_DIR, ENV_FILE, _read_csv

MIGRATIONS = sorted((DATA_DIR.parent / "backend" / "migrations").glob("*.sql"))
POINT = "extensions.st_setsrid(extensions.st_makepoint(%s, %s), 4326)::extensions.geography"


def none_if_empty(value: str) -> str | None:
    return value or None


def load(conn: psycopg.Connection) -> None:
    for row in _read_csv(DATA_DIR / "municipalities.csv"):
        conn.execute(
            f"INSERT INTO municipalities (ine_code, name, location, source, retrieved_at, notes)"
            f" VALUES (%s, %s, {POINT}, %s, %s, %s)",
            (row["ine_code"], row["name"], row["lon"], row["lat"], row["source"],
             none_if_empty(row["retrieved_at"]), none_if_empty(row["notes"])),
        )

    with conn.cursor() as cur:
        cur.executemany(
            f"INSERT INTO gazetteer (ine_code, name, municipality, type, location, source,"
            f" retrieved_at, notes, aliases, ngbe_id) VALUES (%s, %s, %s, %s, {POINT}, %s, %s, %s, %s, %s)",
            [(none_if_empty(r["ine_code"]), r["name"], none_if_empty(r["municipality"]), r["type"],
              r["lon"], r["lat"], r["source"], none_if_empty(r["retrieved_at"]),
              none_if_empty(r["notes"]), none_if_empty(r["aliases"]), none_if_empty(r["ngbe_id"]))
             for r in _read_csv(DATA_DIR / "gazetteer.csv")],
        )

    base_ids = {}
    for row in _read_csv(DATA_DIR / "bases.csv"):
        base_ids[row["name"]] = conn.execute(
            f"INSERT INTO bases (name, municipality_code, location) VALUES (%s, %s, {POINT}) RETURNING id",
            (row["name"], none_if_empty(row["municipality_code"]), row["lon"], row["lat"]),
        ).fetchone()[0]

    vehicle_ids = {}
    for row in _read_csv(DATA_DIR / "vehicles.csv"):
        vehicle_ids[row["call_sign"]] = conn.execute(
            "INSERT INTO vehicles (call_sign, type, min_crew, water_capacity_l, fuel_percent, base_id, status)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (row["call_sign"], row["type"], row["min_crew"], row["water_capacity_l"],
             row["fuel_percent"], base_ids.get(row["base"]), row["status"]),
        ).fetchone()[0]

    for row in _read_csv(DATA_DIR / "personnel.csv"):
        conn.execute(
            "INSERT INTO personnel (call_sign, role, shift, base_id, vehicle_id, on_duty_since, status)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (row["call_sign"], row["role"], row["shift"], base_ids.get(row["base"]),
             vehicle_ids.get(row["vehicle"]), none_if_empty(row["on_duty_since"]), row["status"]),
        )


def main() -> None:
    load_dotenv(ENV_FILE, encoding="utf-8-sig")
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        sys.exit("Falta DATABASE_URL en el fichero .env.")

    # autocommit: each migration file runs its own begin/commit.
    with psycopg.connect(url, autocommit=True, prepare_threshold=None, connect_timeout=15) as conn:
        if conn.execute("SELECT to_regclass('public.vehicles')").fetchone()[0] is None:
            for migration in MIGRATIONS:
                conn.execute(migration.read_text(encoding="utf-8"))
                print(f"Aplicada {migration.name}")
        if conn.execute("SELECT exists (SELECT FROM municipalities)").fetchone()[0]:
            sys.exit("La base de datos ya tiene datos: no se carga nada para no duplicarlos.")
        with conn.transaction():
            load(conn)
        for table in ("municipalities", "gazetteer", "bases", "vehicles", "personnel"):
            count = conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            print(f"{table}: {count} filas")


if __name__ == "__main__":
    main()
