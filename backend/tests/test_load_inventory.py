"""The inventory CSVs follow the database rules; the loader only inserts what is missing. No database needed."""

from datetime import date

import pytest

from app.data_source import DATA_DIR
from load_inventory import plan, read_rows

EQUIPMENT = read_rows(DATA_DIR / "equipment.csv")
MAINTENANCE = read_rows(DATA_DIR / "maintenance.csv")
CALL_SIGNS = {r["call_sign"] for r in read_rows(DATA_DIR / "vehicles.csv")}
BASES = {r["name"] for r in read_rows(DATA_DIR / "bases.csv")}


def test_equipment_csv_follows_schema():
    assert len(EQUIPMENT) == 14
    assert len({(r["type"], r["location"]) for r in EQUIPMENT}) == len(EQUIPMENT)
    for r in EQUIPMENT:
        total, available, minimum = (int(r[k]) for k in ("total_quantity", "available_quantity", "min_recommended"))
        assert 0 <= available <= total and minimum >= 0
        assert 0 < len(r["type"]) <= 100 and r["location"] in BASES
        if r["check_due_date"] is not None:
            date.fromisoformat(r["check_due_date"])
    assert sum(r["check_due_date"] is None for r in EQUIPMENT) == 2  # empty fields become None


def test_maintenance_csv_follows_schema():
    assert len(MAINTENANCE) == 10
    for r in MAINTENANCE:
        assert r["call_sign"] in CALL_SIGNS and r["kind"] in ("preventive", "breakdown")
        assert r["closed_at"] is None or date.fromisoformat(r["closed_at"]) >= date.fromisoformat(r["opened_at"])
        for k in ("next_check_date", "itv_expiry_date"):
            if r[k] is not None:
                date.fromisoformat(r[k])
        assert len(r["notes"]) <= 500
    assert [r["call_sign"] for r in MAINTENANCE if r["kind"] == "breakdown" and r["closed_at"] is None] == ["SIM-CA-BFP"]


VEHICLE_IDS = {call_sign: i for i, call_sign in enumerate(sorted(CALL_SIGNS), 1)}


def test_plan_inserts_everything_on_an_empty_database():
    todo = plan(EQUIPMENT, MAINTENANCE, set(), set(), VEHICLE_IDS)
    assert (len(todo["equipment_new"]), len(todo["maintenance_new"])) == (14, 10)
    assert todo["equipment_skip"] == todo["maintenance_skip"] == []
    assert todo["maintenance_new"][0]["vehicle_id"] == VEHICLE_IDS["SIM-CA-BFP"]


def test_plan_skips_what_already_exists():
    existing_equipment = {("Mochilas extintoras", "Parque de bomberos de Calamocha")}
    # Same vehicle and kind, other day: still new. Same day: skipped.
    existing_maintenance = {(VEHICLE_IDS["SIM-CA-BFP"], "breakdown", "2026-12-15"),
                            (VEHICLE_IDS["SIM-TE-VIR"], "preventive", "2025-11-29")}
    todo = plan(EQUIPMENT, MAINTENANCE, existing_equipment, existing_maintenance, VEHICLE_IDS)
    assert [r["location"] for r in todo["equipment_skip"]] == ["Parque de bomberos de Calamocha"]
    assert len(todo["equipment_new"]) == 13
    assert [r["call_sign"] for r in todo["maintenance_skip"]] == ["SIM-CA-BFP"]
    assert len(todo["maintenance_new"]) == 9


def test_plan_stops_on_an_unknown_call_sign():
    with pytest.raises(SystemExit, match="SIM-LE-HEL"):
        plan(EQUIPMENT, MAINTENANCE, set(), set(), {k: v for k, v in VEHICLE_IDS.items() if k != "SIM-LE-HEL"})
