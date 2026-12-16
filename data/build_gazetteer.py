"""Build municipalities.csv and gazetteer.csv for the Jiloca comarca.

Input:  nomenclator_comarcas2025.xlsx (IAEST, Nomenclator de Aragon por comarcas 2025).
Coords: CartoCiudad geocoder (IGN), one request at a time, cached on disk.
A coordinate is kept only if name, municipality (INE code) and entity type match
exactly one candidate, and the point falls inside its municipality polygon.
Places ("Paraje") and hermitages come from the IGN NGBE (OGC API Features) and are
assigned to the municipality whose polygon contains them.
Stdlib only. Run from any folder:  python data/build_gazetteer.py
"""
import csv
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent
XLSX = DATA / "nomenclator_comarcas2025.xlsx"
SHEET = "25"  # sheet 25 = Comarca del Jiloca (see the index sheet)
COMARCA = "25 JILOCA"
CACHE = DATA / ".cartociudad_cache.json"  # also holds the NGBE pages
API = "https://www.cartociudad.es/geocoder/api/geocoder"
NOMENCLATOR_SOURCE = "IAEST Nomenclator 2025, sheet 25 (https://www.aragon.es/iaest)"
NGBE_API = "https://api-features.ign.es/collections/namedplace/items"
NGBE_SOURCE = "IGN NGBE, CC BY 4.0 ign.es"
# The NGBE has no hermitage type: hermitages are "Edificacion" or open constructions.
HERMITAGE = re.compile(r"(ermita|santuario)\b", re.IGNORECASE)
FIELDS = ["ine_code", "name", "municipality", "type", "lat", "lon", "source",
          "retrieved_at", "notes", "aliases", "ngbe_id"]
# Everything except 'poblacion' and 'municipio' (CartoCiudad README, no_process values).
NO_PROCESS = ("callejero,carretera,portal,toponimo,ngbe,expendeduria,"
              "punto_recarga_electrica,provincia,comunidad autonoma")
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
LOWER_WORDS = {"de", "del", "la", "las", "los", "el", "y"}


# ---------- xlsx (stdlib) ----------
def read_sheet(path, sheet_name):
    z = zipfile.ZipFile(path)
    shared = ["".join(t.text or "" for t in si.iter(NS + "t"))
              for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(NS + "si")]
    rels = {r.get("Id"): r.get("Target")
            for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    sheet = next(s for s in ET.fromstring(z.read("xl/workbook.xml")).iter(NS + "sheet")
                 if s.get("name") == sheet_name)
    target = "xl/" + rels[sheet.get(RNS + "id")].lstrip("/").removeprefix("xl/")
    for row in ET.fromstring(z.read(target)).iter(NS + "row"):
        out = {}
        for c in row.findall(NS + "c"):
            v = c.find(NS + "v")
            if v is None:
                continue
            out[re.match(r"[A-Z]+", c.get("r")).group()] = (
                shared[int(v.text)] if c.get("t") == "s" else v.text)
        yield out


# ---------- names ----------
def display_name(raw):
    """'POYO DEL CID (EL)' -> 'El Poyo del Cid'."""
    m = re.fullmatch(r"(.*) \((EL|LA|LOS|LAS)\)", raw.strip())
    words = (f"{m.group(2)} {m.group(1)}" if m else raw).lower().split()
    return " ".join(w if i and w in LOWER_WORDS else w.capitalize() for i, w in enumerate(words))


def same_name(a, b):
    # Case-insensitive but accent-sensitive: an accent difference counts as a doubt.
    return " ".join(unicodedata.normalize("NFC", a).casefold().split()) == \
           " ".join(unicodedata.normalize("NFC", b).casefold().split())


# ---------- CartoCiudad with cache ----------
def load_cache():
    return json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}


def get(cache, endpoint, **params):
    return fetch(cache, f"{API}/{endpoint}?{urllib.parse.urlencode(params)}")


def fetch(cache, url):
    if url not in cache:
        req = urllib.request.Request(url, headers={"User-Agent": "jiloca-sim-gazetteer"})
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read().decode("utf-8")
        cache[url] = {"retrieved_at": datetime.now(timezone.utc).date().isoformat(),
                      "response": json.loads(body) if body.strip() else None}
        CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        time.sleep(1)  # one request at a time, politely spaced
    return url, cache[url]


# ---------- geometry ----------
def parse_multipolygon(wkt):
    """WKT MULTIPOLYGON -> list of rings [(lon, lat), ...] (holes included)."""
    return [[tuple(map(float, p.split())) for p in ring.split(",")]
            for ring in re.findall(r"\(([^()]+)\)", wkt)]


def point_in_rings(lon, lat, rings):
    """Even-odd ray casting over all rings, so holes are handled."""
    inside = False
    for ring in rings:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
    return inside


# ---------- main ----------
def geocode(cache, name, muni_name, muni_code, kind):
    """kind: 'poblacion' or 'Municipio'. Returns (lat, lon, source_url, date, note)."""
    url, hit = get(cache, "candidates", q=name, provincia_filter="Teruel",
                   municipio_filter=muni_name, no_process=NO_PROCESS, limit=20)
    cands = hit["response"] or []
    field = "poblacion" if kind == "poblacion" else "muni"
    ok = [c for c in cands if c.get("type", "").lower() == kind.lower()
          and c.get("muniCode") == muni_code and same_name(c.get(field) or "", name)]
    if len(ok) != 1:
        seen = "; ".join(f"{c.get('type')}:{c.get(field)} ({c.get('muniCode')})" for c in cands
                         if c.get("type", "").lower() in ("poblacion", "municipio")) or "none"
        reason = "no exact match" if not ok else f"{len(ok)} exact matches"
        return None, None, url, hit["retrieved_at"], \
            f"CartoCiudad: {reason} for type={kind}, name, INE {muni_code}. Candidates: {seen}"
    url, hit = get(cache, "find", id=ok[0]["id"], type=ok[0]["type"])
    r = hit["response"] or {}
    if not r.get("lat") or not r.get("lng"):
        return None, None, url, hit["retrieved_at"], "CartoCiudad find returned no coordinates"
    return r["lat"], r["lng"], url, hit["retrieved_at"], ""


def ngbe_rows(cache, polygons, munis):
    """Places and hermitages from the NGBE that fall inside one of the municipalities."""
    pts = [p for rings in polygons.values() for ring in rings for p in ring]
    bbox = ",".join(f"{v:.3f}" for v in (min(x for x, _ in pts) - .01, min(y for _, y in pts) - .01,
                                          max(x for x, _ in pts) + .01, max(y for _, y in pts) + .01))
    url, rows = f"{NGBE_API}?f=json&limit=1000&bbox={bbox}", []
    while url:
        _, hit = fetch(cache, url)
        for f in hit["response"]["features"]:
            p = f["properties"]
            kind = ("place" if p["tipo"] == "Paraje"
                    else "hermitage" if HERMITAGE.match(p["etiqueta"]) else None)
            if not kind:
                continue
            lon, lat = f["geometry"]["coordinates"][:2]
            inside = [c for c, rings in polygons.items() if point_in_rings(lon, lat, rings)]
            if not inside:
                continue  # outside the comarca
            rows.append({
                "ine_code": "", "name": p["etiqueta"], "municipality": munis[inside[0]],
                "type": kind, "lat": f"{lat:.6f}", "lon": f"{lon:.6f}",
                "source": f"{NGBE_SOURCE} | {NGBE_API}/{f['id']}",
                "retrieved_at": hit["retrieved_at"],
                "notes": "" if len(inside) == 1 else
                         "Also inside " + ", ".join(munis[c] for c in inside[1:]),
                "aliases": "",  # the NGBE gives no alternative names for these types
                "ngbe_id": str(f["id"]),
            })
        url = next((l["href"] for l in hit["response"]["links"] if l["rel"] == "next"), None)
        if url and "f=json" not in url:
            url += "&f=json"
    return sorted(rows, key=lambda r: (r["municipality"], r["type"], r["name"], r["ngbe_id"]))


def main():
    assert point_in_rings(0.5, 0.5, [[(0, 0), (1, 0), (1, 1), (0, 1)]])
    assert not point_in_rings(0.5, 0.5, [[(0, 0), (1, 0), (1, 1), (0, 1)],
                                         [(.2, .2), (.8, .2), (.8, .8), (.2, .8)]])
    assert display_name("VILLAREJO DE LOS OLMOS (EL)") == "El Villarejo de los Olmos"

    rows = [r for r in read_sheet(XLSX, SHEET) if r.get("B") == COMARCA]
    munis = {r["D"][:5]: display_name(r["E"]) for r in rows if r["C"].startswith("1.")}
    entities = [r for r in rows if r["C"].startswith("2.")]  # singular entities
    assert len(munis) == 40, len(munis)

    cache = load_cache()
    polygons = {}
    municipalities = []
    for code, mname in munis.items():
        _, hit = get(cache, "find", id=code, type="Municipio")
        geom = (hit["response"] or {}).get("geom")
        polygons[code] = parse_multipolygon(geom) if geom else None

    gazetteer = []
    for r in entities:
        code = r["D"]
        mcode = code[:5]
        name, mname = display_name(r["E"]), munis[mcode]
        lat, lon, url, date, note = geocode(cache, name, mname, mcode, "poblacion")
        if lat is not None and polygons[mcode] is None:
            lat = lon = None
            note = "Municipality polygon not available, could not verify location"
        elif lat is not None and not point_in_rings(lon, lat, polygons[mcode]):
            note = f"Rejected: CartoCiudad point {lat:.6f},{lon:.6f} is outside {mname}"
            lat = lon = None
        gazetteer.append({
            "ine_code": code, "name": name, "municipality": mname,
            "type": "municipality" if name == mname else "locality",
            "lat": f"{lat:.6f}" if lat is not None else "",
            "lon": f"{lon:.6f}" if lon is not None else "",
            "source": f"{NOMENCLATOR_SOURCE} | {url}", "retrieved_at": date, "notes": note,
            "aliases": "", "ngbe_id": "",
        })

    for code, mname in munis.items():
        seat = [g for g in gazetteer if g["ine_code"][:5] == code and g["type"] == "municipality"]
        assert len(seat) == 1, (code, mname)
        s = seat[0]
        municipalities.append({
            "ine_code": code, "name": mname, "lat": s["lat"], "lon": s["lon"],
            "source": s["source"], "retrieved_at": s["retrieved_at"],
            "notes": "Point of the main town (" + s["ine_code"] + ")" + (f". {s['notes']}" if s["notes"] else ""),
        })

    gazetteer += ngbe_rows(cache, {c: p for c, p in polygons.items() if p}, munis)

    # Self-checks before writing anything. Names repeat (e.g. "La Dehesa" in several
    # municipalities), so uniqueness is on the official ids, not on name+municipality.
    codes = [m["ine_code"] for m in municipalities]
    assert len(codes) == len(set(codes)) == 40, "duplicate municipality"
    for key in ("ine_code", "ngbe_id"):
        keys = [g[key] for g in gazetteer if g[key]]
        assert len(keys) == len(set(keys)), f"duplicate {key}"
    assert all(bool(g["ine_code"]) != bool(g["ngbe_id"]) for g in gazetteer), "row needs one id"
    same = [(g["name"], g["type"], g["lat"], g["lon"]) for g in gazetteer]
    assert len(same) == len(set(same)), "duplicate name+type+point"
    assert all(g["name"] and g["type"] and g["source"] for g in gazetteer), "missing field"
    code_of = {m: c for c, m in munis.items()}
    for g in gazetteer:
        if g["lat"]:
            assert point_in_rings(float(g["lon"]), float(g["lat"]), polygons[code_of[g["municipality"]]]), g

    for path, table in ((DATA / "gazetteer.csv", gazetteer),
                        (DATA / "municipalities.csv", municipalities)):
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS if table is gazetteer else list(table[0]))
            w.writeheader()
            w.writerows(table)

    missing = [g for g in gazetteer if not g["lat"]]
    print(f"gazetteer.csv: {len(gazetteer)} rows, {len(missing)} without coordinates")
    print("  by type:", {t: sum(g["type"] == t for g in gazetteer)
                         for t in ("municipality", "locality", "place", "hermitage")})
    print(f"municipalities.csv: {len(municipalities)} rows")
    for g in missing:
        print(f"  - {g['name']} ({g['municipality']}): {g['notes']}")


if __name__ == "__main__":
    main()
