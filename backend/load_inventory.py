"""Load the fictitious equipment and maintenance records (data/*.csv) into the database.

Only inserts what is missing; never deletes or changes existing rows.
Without --apply it only prints the plan. With --apply everything goes in one transaction.

    .venv\\Scripts\\python.exe load_inventory.py [--apply]
"""

import csv
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from app.data_source import DATA_DIR, ENV_FILE, DbSource

ACTOR = "seed"
REASON = "T10: datos ficticios de partida"
# Dates in the CSV are local days; stored as midnight in Madrid so the day never shifts.
TZ = "Europe/Madrid"


def read_rows(path: Path) -> list[dict]:
    """CSV rows with empty fields as None."""
    with path.open(encoding="utf-8", newline="") as f:
        return [{k: (v or None) for k, v in row.items()} for row in csv.DictReader(f)]


def plan(equipment: list[dict], maintenance: list[dict], existing_equipment: set[tuple],
         existing_maintenance: set[tuple], vehicle_ids: dict[str, int]) -> dict[str, list[dict]]:
    """Split the CSV rows into what to insert and what already exists.

    existing_equipment holds (type, location); existing_maintenance holds (vehicle_id, kind, "YYYY-MM-DD").
    """
    unknown = sorted({r["call_sign"] for r in maintenance} - vehicle_ids.keys())
    if unknown:
        raise SystemExit(f"Indicativos que no están en vehicles: {', '.join(unknown)}. No se escribe nada.")
    result = {"equipment_new": [], "equipment_skip": [], "maintenance_new": [], "maintenance_skip": []}
    for row in equipment:
        seen = (row["type"], row["location"]) in existing_equipment
        result["equipment_skip" if seen else "equipment_new"].append(row)
    for row in maintenance:
        row = {**row, "vehicle_id": vehicle_ids[row["call_sign"]]}
        seen = (row["vehicle_id"], row["kind"], row["opened_at"]) in existing_maintenance
        result["maintenance_skip" if seen else "maintenance_new"].append(row)
    return result


def insert(conn, todo: dict[str, list[dict]]) -> None:
    for row in todo["equipment_new"]:
        item_id = conn.execute(
            "INSERT INTO equipment (type, total_quantity, available_quantity, min_recommended, location,"
            " check_due_date) VALUES (%(type)s, %(total_quantity)s, %(available_quantity)s,"
            " %(min_recommended)s, %(location)s, %(check_due_date)s) RETURNING id", row,
        ).fetchone()["id"]
        DbSource._log(conn, ACTOR, "equipment.created", "equipment", item_id, reason=REASON)
    for row in todo["maintenance_new"]:
        record_id = conn.execute(
            "INSERT INTO maintenance_records (vehicle_id, kind, opened_at, closed_at, next_check_date,"
            " itv_expiry_date, notes) VALUES (%(vehicle_id)s, %(kind)s,"
            " %(opened_at)s::date::timestamp AT TIME ZONE %(tz)s,"
            " %(closed_at)s::date::timestamp AT TIME ZONE %(tz)s,"
            " %(next_check_date)s, %(itv_expiry_date)s, %(notes)s) RETURNING id", {**row, "tz": TZ},
        ).fetchone()["id"]
        DbSource._log(conn, ACTOR, "maintenance.created", "maintenance", record_id, reason=REASON)


def main(apply: bool) -> None:
    load_dotenv(ENV_FILE, encoding="utf-8-sig")
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise SystemExit("Falta DATABASE_URL en el .env")
    equipment = read_rows(DATA_DIR / "equipment.csv")
    maintenance = read_rows(DATA_DIR / "maintenance.csv")

    with DbSource(url)._connect() as conn:  # commits on exit, rolls back on any error
        conn.read_only = not apply
        vehicle_ids = {r["call_sign"]: r["id"] for r in conn.execute("SELECT id, call_sign FROM vehicles")}
        existing_equipment = {(r["type"], r["location"]) for r in conn.execute("SELECT type, location FROM equipment")}
        existing_maintenance = {
            (r["vehicle_id"], r["kind"], r["day"]) for r in conn.execute(
                "SELECT vehicle_id, kind, to_char(opened_at AT TIME ZONE %s, 'YYYY-MM-DD') AS day"
                " FROM maintenance_records", (TZ,))
        }
        todo = plan(equipment, maintenance, existing_equipment, existing_maintenance, vehicle_ids)

        for label, key, describe in (
            ("Material", "equipment", lambda r: f"{r['type']} | {r['location']}"),
            ("Mantenimiento", "maintenance", lambda r: f"{r['call_sign']} | {r['kind']} | {r['opened_at']}"),
        ):
            print(f"{label}: {len(todo[key + '_new'])} a insertar, {len(todo[key + '_skip'])} ya existen")
            for row in todo[key + "_new"]:
                print(f"  + {describe(row)}")
            for row in todo[key + "_skip"]:
                print(f"  = {describe(row)}")

        if apply:
            insert(conn, todo)
            print("Guardado.")
        else:
            print("Prueba en seco: no se ha escrito nada. Usa --apply para guardar.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main("--apply" in sys.argv[1:])
