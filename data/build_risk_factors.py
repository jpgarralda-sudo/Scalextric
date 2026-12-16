"""Builds the simulated risk factors used by the priority queue (T45).

Inputs:  nomenclator_comarcas2025.xlsx (real population per settlement) and gazetteer.csv.
Outputs: risk_factors.csv (one row per settlement) and wind.json (one simulated wind).
Standard library only. Run from the Scalextric folder: python data/build_risk_factors.py
"""

import csv
import json
import math

from build_gazetteer import DATA, SHEET, XLSX, read_sheet

# Invented ratio: the source has no dwelling count
PEOPLE_PER_HOME = 2.5

# Invented scenario. Easterly wind matches calls C10 and C14, where smoke
# from a fire to the east reaches the caller
WIND = {"simulated": True, "from_deg": 90, "speed_kmh": 25}

FIELDS = ["ine_code", "name", "municipality", "lat", "lon",
          "population", "over_65", "homes", "people_at_risk"]


def main():
    census = {row["D"]: row for row in read_sheet(XLSX, SHEET) if "D" in row}

    with open(DATA / "gazetteer.csv", encoding="utf-8", newline="") as file:
        places = [p for p in csv.DictReader(file) if p["type"] in ("municipality", "locality")]

    rows = []
    for place in places:
        entry = census[place["ine_code"]]  # a missing code must stop the build
        population = int(float(entry["F"]))
        over_65 = int(float(entry["K"]))
        assert 0 <= over_65 <= population, place["name"]
        rows.append({
            **{key: place[key] for key in ("ine_code", "name", "municipality", "lat", "lon")},
            "population": population,
            "over_65": over_65,
            "homes": math.ceil(population / PEOPLE_PER_HOME),
            # Simulation criterion: residents over 65 count as people at risk
            "people_at_risk": over_65,
        })

    assert len({r["ine_code"] for r in rows}) == len(rows), "duplicated settlement"

    with open(DATA / "risk_factors.csv", "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    (DATA / "wind.json").write_text(json.dumps(WIND, indent=2) + "\n", encoding="utf-8")

    print(f"{len(rows)} settlements, {sum(r['population'] for r in rows)} residents, "
          f"{sum(r['over_65'] for r in rows)} over 65")


if __name__ == "__main__":
    main()
