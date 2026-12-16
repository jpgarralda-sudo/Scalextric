"""Where the API reads and writes its data: the CSV files in data/ or the database.

Both sources expose the same methods. DATA_SOURCE picks one ("csv" by default).
"""

import csv
import os
from collections import Counter
from functools import lru_cache
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env"  # ignored by git
DATA_DIR = ROOT / "data"


def _read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


class CsvSource:
    """Reads data/*.csv once; changes live in memory and are lost on restart.

    Ids follow the row order of each file, the order T13 should load them in.
    """

    def __init__(self, data_dir: Path = DATA_DIR):
        self._data_dir = data_dir
        self._bases = [
            {"id": i, "name": row["name"], "municipality_code": row["municipality_code"] or None,
             "lat": float(row["lat"]), "lon": float(row["lon"])}
            for i, row in enumerate(_read_csv(data_dir / "bases.csv"), 1)
        ]
        base_ids = {base["name"]: base["id"] for base in self._bases}
        crew = Counter(row["vehicle"] for row in _read_csv(data_dir / "personnel.csv") if row["vehicle"])
        self._vehicles = {}
        for i, row in enumerate(_read_csv(data_dir / "vehicles.csv"), 1):
            if row["base"] and row["base"] not in base_ids:
                raise ValueError(f"vehicles.csv: unknown base {row['base']!r} for {row['call_sign']}")
            self._vehicles[i] = {
                "id": i,
                "call_sign": row["call_sign"],
                "type": row["type"],
                "status": row["status"],
                "base_id": base_ids.get(row["base"]),
                "min_crew": int(row["min_crew"]),
                "crew_count": crew[row["call_sign"]],
                "water_capacity_l": int(row["water_capacity_l"]),
                "fuel_percent": int(row["fuel_percent"]),
            }

    def list_municipalities(self) -> list[dict]:
        return [{"ine_code": row["ine_code"], "name": row["name"], "lat": float(row["lat"]), "lon": float(row["lon"])}
                for row in _read_csv(self._data_dir / "municipalities.csv")]

    def list_bases(self) -> list[dict]:
        return [dict(base) for base in self._bases]

    def list_vehicles(self, status: str | None = None) -> list[dict]:
        return [dict(v) for v in self._vehicles.values() if status is None or v["status"] == status]

    def set_vehicle_status(self, vehicle_id: int, status: str) -> dict | None:
        vehicle = self._vehicles.get(vehicle_id)
        if vehicle is None:
            return None
        vehicle["status"] = status
        return dict(vehicle)


_LAT_LON = (
    "extensions.st_y(location::extensions.geometry) AS lat, "
    "extensions.st_x(location::extensions.geometry) AS lon"
)

_VEHICLE_SELECT = """
    SELECT v.id, v.call_sign, v.type, v.status, v.base_id, v.min_crew,
           (SELECT count(*) FROM personnel p WHERE p.vehicle_id = v.id)::int AS crew_count,
           v.water_capacity_l, v.fuel_percent
    FROM vehicles v
"""


class DbSource:
    """Reads and writes the database at DATABASE_URL (Supabase, direct connection)."""

    def __init__(self, url: str):
        self._url = url

    def _connect(self):
        # shortcut: one connection per request, no pool; add psycopg_pool if load grows.
        # prepare_threshold=None keeps it working behind Supabase's poolers.
        return psycopg.connect(self._url, row_factory=dict_row, prepare_threshold=None)

    def list_municipalities(self) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(
                "SELECT ine_code, name, " + _LAT_LON + " FROM municipalities ORDER BY ine_code"
            ).fetchall()

    def list_bases(self) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(
                "SELECT id, name, municipality_code, " + _LAT_LON + " FROM bases ORDER BY id"
            ).fetchall()

    def list_vehicles(self, status: str | None = None) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(
                _VEHICLE_SELECT + " WHERE %(status)s::text IS NULL OR v.status = %(status)s ORDER BY v.id",
                {"status": status},
            ).fetchall()

    def set_vehicle_status(self, vehicle_id: int, status: str) -> dict | None:
        with self._connect() as conn:  # one transaction, committed on exit
            updated = conn.execute(
                "UPDATE vehicles SET status = %s WHERE id = %s RETURNING id", (status, vehicle_id)
            ).fetchone()
            if updated is None:
                return None
            return conn.execute(_VEHICLE_SELECT + " WHERE v.id = %s", (vehicle_id,)).fetchone()


@lru_cache
def get_source() -> CsvSource | DbSource:
    """FastAPI dependency; cached so the CSV changes survive between requests."""
    load_dotenv(ENV_FILE, encoding="utf-8-sig")
    kind = os.environ.get("DATA_SOURCE", "csv").strip() or "csv"
    if kind == "csv":
        return CsvSource()
    if kind == "db":
        url = os.environ.get("DATABASE_URL", "").strip()
        if not url:
            raise RuntimeError("DATA_SOURCE=db needs DATABASE_URL in the .env file")
        return DbSource(url)
    raise RuntimeError(f"DATA_SOURCE must be 'csv' or 'db', not {kind!r}")
