"""Append official county population and site-grain contextual features; no model fits.

County population is a broad geographic proxy, not population near a well.
Vintage 2025 estimates reference July 2025 and were released March 2026.
"""

import sys
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sqlite3
import urllib.request

if __package__:
    from ..database_views import protect_raw_tables
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from database_views import protect_raw_tables

URL = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/counties/totals/co-est2025-alldata.csv"
SOURCE_ID = "census_county_population_2025"
RAW_PATH = Path("data/raw/us_census/2025/co-est2025-alldata.csv")
BOUNDARY_PATH = Path("apps/orphan_well_explorer/data/co_counties.geojson")
SNAPSHOT = "gis_2026_11_08"
RAW_TABLE = "raw_census_county_population"


def download_population(path=RAW_PATH):
    path = Path(path)
    manifest_path = path.parent / "download_manifest.json"
    if not path.exists():
        with urllib.request.urlopen(URL, timeout=60) as response:
            content = response.read()
            headers = dict(response.headers)
        # Validate structure before preserving a successful download.
        read_population(content)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        manifest_path.write_text(
            json.dumps(
                {
                    "url": URL,
                    "sha256": hashlib.sha256(content).hexdigest(),
                    "bytes": len(content),
                    "headers": headers,
                    "retrieved_at": datetime.now(timezone.utc).isoformat(),
                    "estimate_date": "2025-07-01",
                    "release_month": "2026-03",
                    "encoding": "cp1252",
                },
                indent=2,
            )
            + "\n"
        )
    content = path.read_bytes()
    if manifest_path.exists():
        expected = json.loads(manifest_path.read_text())["sha256"]
        if hashlib.sha256(content).hexdigest() != expected:
            raise ValueError("Population download hash differs from preserved manifest")
    read_population(content)
    return content


def fips(state, county):
    """Preserve canonical Census zero-padded state/county identity."""
    if not str(state).strip().isdigit() or not str(county).strip().isdigit():
        raise ValueError("Invalid state/county FIPS")
    result = str(state).strip().zfill(2) + str(county).strip().zfill(3)
    if len(result) != 5:
        raise ValueError("Invalid FIPS width")
    return result


def read_population(content):
    reader = csv.DictReader(io.StringIO(content.decode("cp1252")))
    required = {"SUMLEV", "STATE", "COUNTY", "CTYNAME", "POPESTIMATE2025"}
    if not required.issubset(reader.fieldnames or []):
        raise ValueError("Unexpected Census population CSV schema")
    rows = list(reader)
    county = {}
    for number, row in enumerate(rows, 1):
        if row["SUMLEV"].strip() != "050" or row["STATE"].strip().zfill(2) != "08":
            continue
        key = fips(row["STATE"], row["COUNTY"])
        pop = int(row["POPESTIMATE2025"])
        if key in county or pop <= 0:
            raise ValueError("Duplicate Colorado county or invalid population")
        county[key] = {"name": row["CTYNAME"], "population": pop, "raw_row_number": number}
    if len(county) != 64:
        raise ValueError("Expected all 64 Colorado county estimates")
    return reader.fieldnames, rows, county


def ring_position(point, ring, tolerance=1e-10):
    """Return inside=1, outside=0, boundary=-1 for a longitude/latitude ring."""
    x, y = point
    inside = False
    for a, b in zip(ring, ring[1:] + ring[:1]):
        ax, ay = a[:2]
        bx, by = b[:2]
        cross = (x - ax) * (by - ay) - (y - ay) * (bx - ax)
        if (
            abs(cross) <= tolerance
            and min(ax, bx) - tolerance <= x <= max(ax, bx) + tolerance
            and min(ay, by) - tolerance <= y <= max(ay, by) + tolerance
        ):
            return -1
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
            inside = not inside
    return int(inside)


def geometry_position(point, geometry):
    kind = geometry["type"]
    polygons = (
        [geometry["coordinates"]] if kind == "Polygon" else geometry["coordinates"] if kind == "MultiPolygon" else None
    )
    if polygons is None:
        raise ValueError("Only polygon county boundaries are supported")
    found = False
    for polygon in polygons:
        outer = ring_position(point, polygon[0])
        if outer == -1:
            return -1
        if not outer:
            continue
        in_hole = False
        for hole in polygon[1:]:
            hit = ring_position(point, hole)
            if hit == -1:
                return -1
            in_hole |= bool(hit)
        found |= not in_hole
    return int(found)


def prepare_boundaries(document):
    result = []
    for feature in document["features"]:
        properties = feature["properties"]
        key = str(properties.get("fips", properties.get("GEOID", "")))
        if not re.fullmatch(r"08\d{3}", key):
            raise ValueError("Boundary lacks canonical Colorado county FIPS")
        geom = feature["geometry"]
        rings = geom["coordinates"] if geom["type"] == "Polygon" else [r for p in geom["coordinates"] for r in p]
        points = [p for r in rings for p in r]
        bounds = (
            min(p[0] for p in points),
            min(p[1] for p in points),
            max(p[0] for p in points),
            max(p[1] for p in points),
        )
        land = properties.get("ALAND")
        result.append((key, geom, bounds, float(land) if land is not None else None))
    if len({r[0] for r in result}) != len(result):
        raise ValueError("Duplicate boundary FIPS")
    return result


def county_for_point(point, boundaries):
    matches = []
    for key, geom, (xmin, ymin, xmax, ymax), _ in boundaries:
        if not xmin <= point[0] <= xmax or not ymin <= point[1] <= ymax:
            continue
        hit = geometry_position(point, geom)
        if hit == -1:
            return None, "point_on_county_boundary"
        if hit:
            matches.append(key)
    if len(matches) != 1:
        return None, "county_polygon_ambiguous" if matches else "point_outside_counties"
    return matches[0], None


def assign_population_rows(sites, coordinates, boundaries, populations):
    """One output per input site; require all supplied source points to agree."""
    land = {key: area for key, _, _, area in boundaries}
    output = []
    for loc in sites:
        points = sorted(coordinates.get(loc, set()))
        matches = [county_for_point(p, boundaries) for p in points]
        flags = sorted({reason for _, reason in matches if reason})
        counties = {key for key, _ in matches if key}
        if not points:
            flags.append("missing_valid_coordinates")
        if len(counties) > 1:
            flags.append("site_points_cross_counties")
        key = next(iter(counties)) if len(counties) == 1 and not flags else None
        population = populations[key]["population"] if key in populations else None
        area = land.get(key)
        density = population / (area / 1_000_000) if population is not None and area is not None and area > 0 else None
        output.append(
            {
                "location_id": loc,
                "county_fips": key,
                "county_population_2025": population,
                "county_population_density_per_km2": density,
                "quality_flags": flags,
                "coordinates": points,
                "population_raw_row_number": populations[key]["raw_row_number"] if key else None,
            }
        )
    if len(output) != len(sites) or len({r["location_id"] for r in output}) != len(sites):
        raise ValueError("Site cardinality changed")
    return output


def add_population_features(
    database="data/amlp.sqlite",
    version="population_v1",
    output_dir="artifacts/population_v1",
    population_path=RAW_PATH,
    boundary_path=BOUNDARY_PATH,
):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", version):
        raise ValueError("Invalid feature version")
    out = Path(output_dir)
    if (out / "population_qa.json").exists():
        raise ValueError("Output already exists; choose a new path")
    content = download_population(population_path)
    fields, raw, populations = read_population(content)
    boundary_bytes = Path(boundary_path).read_bytes()
    boundaries = prepare_boundaries(json.loads(boundary_bytes))
    if set(populations) != {b[0] for b in boundaries}:
        raise ValueError("Boundary/population county sets differ")
    conn = sqlite3.connect(database)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    boundary_source = conn.execute("SELECT sha256 FROM meta_sources WHERE source_id='county_boundaries'").fetchone()
    if not boundary_source or boundary_source[0] != hashlib.sha256(boundary_bytes).hexdigest():
        raise ValueError("Boundary bytes differ from registered source")
    if (
        conn.execute("SELECT 1 FROM sqlite_master WHERE name='ml_population_features'").fetchone()
        and conn.execute("SELECT 1 FROM ml_population_features WHERE feature_version=?", (version,)).fetchone()
    ):
        raise ValueError("Feature version exists; original models/features cannot be overwritten")
    cohort = list(conn.execute("SELECT location_id FROM research_current_open_sites ORDER BY location_id"))
    sites = [r["location_id"] for r in cohort]
    coordinates = defaultdict(set)
    raw_refs = defaultdict(list)
    for r in conn.execute(
        "SELECT r.* FROM raw_ecmc_owp r JOIN research_current_open_sites s ON TRIM(r.SiteID)=s.location_id WHERE r._raw_source_id='owp_2026' AND TRIM(r.TypeID)='Location ID'"
    ):
        loc = r["SiteID"].strip()
        raw_refs[loc].append(r["_raw_row_number"])
        try:
            lat, lon = float(r["Latitude"]), float(r["Longitude"])
            if math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
                coordinates[loc].add((lon, lat))
        except (TypeError, ValueError):
            pass
    derived = assign_population_rows(sites, coordinates, boundaries, populations)
    source_hash = hashlib.sha256(content).hexdigest()
    # Comparison only: current GIS API county codes do not replace polygon failures.
    gis_counties = defaultdict(set)
    for r in conn.execute(
        "SELECT location_id,county_code FROM harm_well_observations WHERE snapshot_id=? AND county_code IS NOT NULL",
        (SNAPSHOT,),
    ):
        if r["county_code"].isdigit():
            gis_counties[r["location_id"]].add(fips("08", r["county_code"]))
    compare = Counter()
    for r in derived:
        codes = gis_counties[r["location_id"]]
        if r["county_fips"] and len(codes) == 1:
            agrees = r["county_fips"] in codes
            compare["agree" if agrees else "disagree"] += 1
            if not agrees:
                r["quality_flags"].append("gis_county_code_disagreement")
                r["gis_county_codes"] = sorted(codes)
    ranked = {r[0] for r in conn.execute("SELECT location_id FROM research_current_open_ranked_sites")}
    qa = {
        "feature_version": version,
        "source_url": URL,
        "source_sha256": source_hash,
        "estimate_date": "2025-07-01",
        "vintage": 2025,
        "release_month": "2026-03",
        "raw_national_rows": len(raw),
        "colorado_counties": len(populations),
        "sites": len(derived),
        "population_available": sum(r["county_population_2025"] is not None for r in derived),
        "ranked_sites": len(ranked),
        "ranked_population_available": sum(
            r["location_id"] in ranked and r["county_population_2025"] is not None for r in derived
        ),
        "county_codes_used": len({r["county_fips"] for r in derived if r["county_fips"]}),
        "flags": dict(Counter(f for r in derived for f in r["quality_flags"])),
        "gis_county_comparison": dict(compare),
        "boundary_sha256": hashlib.sha256(boundary_bytes).hexdigest(),
        "density_available": sum(r["county_population_density_per_km2"] is not None for r in derived),
        "density_limitation": "Existing county boundaries have no ALAND; no area inferred from simplified geometry.",
        "meaning": "County-wide resident population, not nearby residents or exposure. Repeated county values are contextual proxies; no new model fitted.",
    }
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT sha256 FROM meta_sources WHERE source_id=?", (SOURCE_ID,)).fetchone()
        if existing and existing[0] != source_hash:
            raise ValueError("Source ID already represents different bytes")
        if not existing:
            conn.execute(
                "INSERT INTO meta_sources VALUES(?,?,?,?,?,?,?)",
                (
                    SOURCE_ID,
                    str(population_path),
                    source_hash,
                    len(content),
                    "csv",
                    None,
                    json.dumps(
                        {
                            "url": URL,
                            "encoding": "cp1252",
                            "estimate_date": "2025-07-01",
                            "release_month": "2026-03",
                            "vintage": 2025,
                        }
                    ),
                ),
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS "
                + RAW_TABLE
                + "(_raw_source_id TEXT NOT NULL REFERENCES meta_sources,_raw_row_number INTEGER NOT NULL,_raw_metadata_json TEXT NOT NULL,"
                + ",".join('"' + f + '" TEXT' for f in fields)
                + ",PRIMARY KEY(_raw_source_id,_raw_row_number))"
            )
            conn.executemany(
                "INSERT INTO " + RAW_TABLE + " VALUES(" + ",".join("?" for _ in range(len(fields) + 3)) + ")",
                [
                    (
                        SOURCE_ID,
                        i,
                        json.dumps({"encoding": "cp1252", "csv_record_number": i + 1}),
                        *[r[f] for f in fields],
                    )
                    for i, r in enumerate(raw, 1)
                ],
            )
            conn.execute(
                "INSERT INTO meta_raw_tables VALUES(?,?,?,?,?,?)",
                (
                    RAW_TABLE,
                    SOURCE_ID,
                    Path(population_path).name,
                    len(raw),
                    json.dumps([{"position": i, "name": f, "original_name": f} for i, f in enumerate(fields, 1)]),
                    json.dumps(
                        {
                            "format": "csv",
                            "encoding": "cp1252",
                            "source_header": fields,
                            "header_row_number": 1,
                            "archive_member": None,
                        }
                    ),
                ),
            )
            conn.execute(
                "INSERT INTO raw_source_artifacts VALUES(?,?,?,?)",
                (SOURCE_ID, 1, json.dumps({"path": str(population_path), "sha256": source_hash}), content),
            )
            conn.execute(
                "INSERT INTO meta_raw_tables VALUES(?,?,?,?,?,?)",
                (
                    "raw_source_artifacts",
                    SOURCE_ID,
                    "original_source_file",
                    1,
                    json.dumps([{"position": 1, "name": "artifact_bytes", "original_name": "artifact_bytes"}]),
                    json.dumps({"format": "original_artifact_bytes", "sqlite_types": {"artifact_bytes": "BLOB"}}),
                ),
            )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS harm_county_population(county_fips TEXT NOT NULL,vintage INTEGER NOT NULL,estimate_date TEXT NOT NULL,county_name TEXT NOT NULL,population INTEGER NOT NULL CHECK(population>0),source_id TEXT NOT NULL REFERENCES meta_sources,raw_row_number INTEGER NOT NULL,PRIMARY KEY(county_fips,vintage))"
        )
        if not existing:
            conn.executemany(
                "INSERT INTO harm_county_population VALUES(?,?,?,?,?,?,?)",
                [
                    (key, 2025, "2025-07-01", p["name"], p["population"], SOURCE_ID, p["raw_row_number"])
                    for key, p in populations.items()
                ],
            )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS ml_population_features(feature_version TEXT NOT NULL,location_id TEXT NOT NULL REFERENCES harm_sites,county_fips TEXT,vintage INTEGER NOT NULL,county_population_2025 INTEGER,county_population_density_per_km2 REAL,quality_flags TEXT NOT NULL,provenance_json TEXT NOT NULL,PRIMARY KEY(feature_version,location_id),FOREIGN KEY(county_fips,vintage) REFERENCES harm_county_population(county_fips,vintage))"
        )
        conn.executemany(
            "INSERT INTO ml_population_features VALUES(?,?,?,?,?,?,?,?)",
            [
                (
                    version,
                    r["location_id"],
                    r["county_fips"],
                    2025,
                    r["county_population_2025"],
                    r["county_population_density_per_km2"],
                    json.dumps(r["quality_flags"]),
                    json.dumps(
                        {
                            "coordinate_source_id": "owp_2026",
                            "coordinate_raw_rows": raw_refs[r["location_id"]],
                            "coordinates": r["coordinates"],
                            "population_source_id": SOURCE_ID,
                            "population_raw_row_number": r["population_raw_row_number"],
                            "gis_county_codes": r.get("gis_county_codes", []),
                            "boundary_source_id": "county_boundaries",
                            "boundary_sha256": qa["boundary_sha256"],
                        }
                    ),
                )
                for r in derived
            ],
        )
        protect_raw_tables(conn)
        assert conn.execute("SELECT COUNT(*) FROM " + RAW_TABLE + " WHERE _raw_source_id=?", (SOURCE_ID,)).fetchone()[
            0
        ] == len(raw)
        assert conn.execute(
            "SELECT COUNT(*) FROM ml_population_features WHERE feature_version=?", (version,)
        ).fetchone()[0] == len(sites)
        out.mkdir(parents=True, exist_ok=True)
        (out / "population_qa.json").write_text(json.dumps(qa, indent=2) + "\n")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return qa


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--database", default="data/amlp.sqlite")
    p.add_argument("--version", default="population_v1")
    p.add_argument("--output-dir", default="artifacts/population_v1")
    args = p.parse_args()
    print(json.dumps(add_population_features(args.database, args.version, args.output_dir), indent=2))
