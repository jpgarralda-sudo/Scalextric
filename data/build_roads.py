"""Build roads.geojson: the catalogued roads of the Jiloca comarca.

Input:  raw/RT_TERUEL/red_viaria.gpkg (CNIG, "Redes de transporte", province of Teruel,
        GeoPackage, ETRS89 lon/lat EPSG:4258; see SOURCES.md for the download steps).
Clip:   union of the 40 municipality polygons (CartoCiudad, shared cache with
        build_gazetteer.py).
A segment is a road if its class is conventional road or motorway, it is in service and
it belongs to a way whose name is a road reference (A-23, N-234, TE-V-1521...).
Needs shapely:  data/.venv/Scripts/python data/build_roads.py
"""
import collections
import csv
import json
import re
import sqlite3
from datetime import date
from pathlib import Path

from shapely import force_2d, from_wkb, from_wkt, line_merge, set_precision, union_all
from shapely.geometry import mapping

from build_gazetteer import get, load_cache

DATA = Path(__file__).resolve().parent
GPKG = DATA / "raw" / "RT_TERUEL" / "red_viaria.gpkg"
OUT = DATA / "roads.geojson"
SOURCE = "IGR-RT 2026 CC-BY 4.0 scne.es (CNIG, RT_TERUEL red_viaria.gpkg), clipped to the comarca"
ROAD_CLASSES = ("Carretera convencional", "Autopista libre / autovía")
REF = re.compile(r"^[A-Z]{1,2}(-[A-Z])?-\d+[A-Z]?$")  # A-23, N-211A, TE-16, TE-V-1521
OWNER_TYPE = {"Administración General del Estado": "national",
              "Comunidad Autónoma": "regional", "Diputación Provincial": "provincial"}
TOLERANCE = 0.00002  # degrees, about 2 m: keeps the shape at street-map zoom


def gpkg_geometry(blob):
    """GeoPackage binary = 8-byte header + optional envelope + WKB."""
    envelope = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(blob[3] >> 1) & 7]
    return force_2d(from_wkb(bytes(blob[8 + envelope:])))


def comarca_polygon():
    cache = load_cache()
    with open(DATA / "municipalities.csv", encoding="utf-8") as f:
        codes = [r["ine_code"] for r in csv.DictReader(f)]
    polys = [from_wkt(get(cache, "find", id=c, type="Municipio")[1]["response"]["geom"])
             for c in codes]
    assert len(polys) == 40
    return union_all(polys)


def main():
    if not GPKG.exists():
        raise SystemExit(f"Missing {GPKG}. Download it from CNIG first (see SOURCES.md).")
    comarca = comarca_polygon()
    minx, miny, maxx, maxy = comarca.bounds
    db = sqlite3.connect(f"file:{GPKG}?mode=ro", uri=True)
    rows = db.execute(f"""
        SELECT id_tramo, nombre, nombre_alt, titulard, clased, geom FROM rt_tramo_vial
        WHERE fid IN (SELECT id FROM rtree_rt_tramo_vial_geom
                      WHERE maxx >= ? AND minx <= ? AND maxy >= ? AND miny <= ?)
          AND clased IN ({",".join("?" * len(ROAD_CLASSES))}) AND estadofisd = 'En servicio'
        """, (minx, maxx, miny, maxy, *ROAD_CLASSES)).fetchall()

    # Road type = class/owner with most length over the whole road in the province, using only
    # segments not shared with another road: the owner is stored per segment, so a short
    # TE-V road running on a national road's segments would otherwise come out "national".
    province = [r for r in db.execute(f"""
            SELECT id_tramo, nombre, titulard, clased, geom FROM rt_tramo_vial
            WHERE clased IN ({",".join("?" * len(ROAD_CLASSES))}) AND estadofisd = 'En servicio'
            """, ROAD_CLASSES) if REF.match(r[1])]
    refs_of = collections.defaultdict(set)
    for id_tramo, ref, *_ in province:
        refs_of[id_tramo].add(ref)
    kinds = collections.defaultdict(collections.Counter)
    for id_tramo, ref, owner, cls, blob in province:
        if len(refs_of[id_tramo]) == 1:
            kind = "motorway" if cls == ROAD_CLASSES[1] else OWNER_TYPE.get(owner, "unknown")
            kinds[ref][kind] += gpkg_geometry(blob).length

    segments = collections.defaultdict(dict)  # ref -> id_tramo -> geometry
    alt_names = collections.defaultdict(collections.Counter)
    for id_tramo, ref, alt, owner, cls, blob in rows:
        if not REF.match(ref):
            continue
        segments[ref][id_tramo] = gpkg_geometry(blob)
        if alt and alt != "Desconocido":
            alt_names[ref][alt.rstrip(". ")] += 1

    retrieved_at = date.fromtimestamp(GPKG.stat().st_mtime).isoformat()
    features = []
    for ref in sorted(segments):
        geom = union_all(list(segments[ref].values())).intersection(comarca)
        if geom.is_empty or geom.length == 0:
            continue  # only touches the border
        geom = line_merge(geom).simplify(TOLERANCE, preserve_topology=True)
        geom = set_precision(geom, 1e-6)  # 6 decimals; drops slivers that collapse to a point
        assert geom.geom_type in ("LineString", "MultiLineString"), (ref, geom.geom_type)
        features.append({
            "type": "Feature", "id": ref,
            "properties": {
                "id": ref, "ref": ref,
                "name": alt_names[ref].most_common(1)[0][0] if alt_names[ref] else None,
                "road_type": kinds[ref].most_common(1)[0][0],
                "source": SOURCE, "retrieved_at": retrieved_at,
            },
            "geometry": mapping(geom),
        })

    def rounded(coords):  # already on the 1e-6 grid; round() only trims float noise
        return [rounded(c) for c in coords] if isinstance(coords[0], (list, tuple)) \
            else [round(coords[0], 6), round(coords[1], 6)]
    for f in features:
        f["geometry"]["coordinates"] = rounded(f["geometry"]["coordinates"])

    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": features},
                              ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    check(comarca)
    print(f"roads.geojson: {len(features)} roads, {OUT.stat().st_size / 1024:.0f} KB")
    print("  by road_type:", dict(collections.Counter(f["properties"]["road_type"] for f in features)))


def check(comarca):
    """Re-read the written file and validate it as GeoJSON (RFC 7946) and against the comarca."""
    from shapely.geometry import shape
    fc = json.loads(OUT.read_text(encoding="utf-8"))
    assert fc["type"] == "FeatureCollection" and "crs" not in fc
    ids = [f["properties"]["id"] for f in fc["features"]]
    assert len(ids) == len(set(ids)), "duplicate road id"
    area = comarca.buffer(0.0001)  # about 10 m, for rounding at the border
    for f in fc["features"]:
        p = f["properties"]
        assert set(p) == {"id", "ref", "name", "road_type", "source", "retrieved_at"}, p
        assert p["ref"] and p["road_type"] in ("motorway", "national", "regional", "provincial"), p
        g = shape(f["geometry"])
        assert g.geom_type in ("LineString", "MultiLineString") and g.is_valid, p["id"]
        # Inside the lon/lat comarca polygon also proves the [lon, lat] order and ranges.
        assert area.contains(g), f"{p['id']} leaves the comarca"


if __name__ == "__main__":
    main()
