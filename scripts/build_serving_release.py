"""Prepopulate the serving release for the read API from the full research warehouse.

    uv run --locked python scripts/build_serving_release.py --warehouse data/amlp.sqlite

Rebuild the warehouse first (docs/DATA_LAYERS.md "Query and rebuild"). This step
does not use the compact inference extract, which production does not ship.

Writes artifacts/serving/gis_2026_11_08/ (a new folder; releases are never overwritten):
    serving.sqlite   serving_sites: one row per catalog Location ID with official category,
                     remaining wells, coordinates, inspection evidence and quality flags
                     (the import-handoff table shape in API.md), and ml_features: the
                     frozen latest_v1 feature rows the saved model scores
    release.json     snapshot and model IDs, SHA-256 of every file the server loads,
                     warehouse provenance, and reference predictions

Everything comes from the warehouse, read-only: catalog, features and labels from the
frozen latest_v1 ML tables, map points from the stored November OWP rows
(raw_ecmc_owp, source owp_2026). The saved latest_v1 model is not retrained;
scripts/predict.py scores a few reference sites against the warehouse, and the server
repeats those predictions at startup as a smoke check.
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import math
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from train_ml import FEATURES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WAREHOUSE = Path("data/amlp.sqlite")
MODEL_DIR = Path("artifacts/latest_v1")
OUTPUT = Path("artifacts/serving/gis_2026_11_08")
SNAPSHOT_ID = "gis_2026_11_08"
OWP_SOURCE = "owp_2026"
MODEL_VERSION = "latest_v1-random-forest"
DATASET_VERSION = "latest_v1"
FEATURE_CUTOFF = dt.date(2026, 11, 8)
# The two contract examples plus the first sites of each official category, so the
# startup smoke check covers High, Medium and Low predictions.
REFERENCE_SITES = ("159818", "312749")
REFERENCES_PER_CATEGORY = 3
ML_FEATURE_COLUMNS = ["dataset_version", "location_id", *[f for f in FEATURES if f != "predominant_well_class"],
                      "predominant_well_class", "provenance_json", "quality_flags"]

SCHEMA = """
CREATE TABLE serving_sites(
  location_id TEXT PRIMARY KEY CHECK (length(location_id) BETWEEN 1 AND 12
                                      AND location_id NOT GLOB '*[^0-9]*'),
  official_category TEXT CHECK (official_category IN ('Low','Medium','High')),
  remaining_wells INTEGER CHECK (remaining_wells >= 0),
  latitude REAL CHECK (latitude BETWEEN -90 AND 90),
  longitude REAL CHECK (longitude BETWEEN -180 AND 180),
  last_inspection_date TEXT,
  recent_inspection_count INTEGER CHECK (recent_inspection_count >= 0),
  source_url TEXT,
  quality_flags TEXT NOT NULL DEFAULT '[]',
  CHECK ((latitude IS NULL) = (longitude IS NULL))
);
CREATE TABLE ml_features(
  dataset_version TEXT NOT NULL, location_id TEXT NOT NULL REFERENCES serving_sites,
  remaining_wells REAL, linked_well_count REAL, oldest_well_age REAL, median_measured_depth REAL,
  median_vertical_depth REAL, inspection_recency_days REAL, recent_inspection_count REAL,
  predominant_well_class TEXT, provenance_json TEXT NOT NULL, quality_flags TEXT NOT NULL,
  PRIMARY KEY (dataset_version, location_id)
);
"""


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def rows_sha256(rows):
    """Order-sensitive content hash of query rows (for provenance, not security)."""
    digest = hashlib.sha256()
    for row in rows:
        digest.update(json.dumps(list(row), default=str).encode())
        digest.update(b"\n")
    return digest.hexdigest()


def open_warehouse(path):
    path = Path(path)
    if not path.is_file():
        raise SystemExit(f"Warehouse {path} not found. Rebuild it first (docs/DATA_LAYERS.md).")
    db = sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True)
    status = db.execute("SELECT build_status FROM ml_dataset_registry WHERE dataset_version=?",
                        (DATASET_VERSION,)).fetchone()
    if status is None or status[0] != "frozen":
        db.close()
        raise SystemExit(f"Warehouse has no frozen {DATASET_VERSION} dataset; run scripts/build_ml_dataset.py.")
    return db


def site_points(db):
    """Location ID -> distinct valid (lat, lon) points across its stored November OWP rows."""
    points = collections.defaultdict(set)
    query = ("SELECT TRIM(SiteID), Latitude, Longitude FROM raw_ecmc_owp "
             "WHERE _raw_source_id=? AND TRIM(TypeID)='Location ID'")
    for sid, lat, lon in db.execute(query, (OWP_SOURCE,)):
        try:
            lat, lon = float(lat), float(lon)
        except (TypeError, ValueError):
            continue
        if math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
            points[sid].add((lat, lon))
    if not points:
        raise SystemExit(f"Warehouse has no {OWP_SOURCE} OWP rows for map points.")
    return points


def catalog_rows(db):
    rows = db.execute("""
        SELECT f.location_id, t.priority_rank, f.remaining_wells,
               f.inspection_recency_days, f.recent_inspection_count
        FROM ml_features f
        LEFT JOIN ml_targets t ON t.dataset_version = f.dataset_version AND t.location_id = f.location_id
        WHERE f.dataset_version = ? ORDER BY f.location_id""", (DATASET_VERSION,)).fetchall()
    points = site_points(db)
    out = []
    for sid, rank, wells, recency, count in rows:
        flags = []
        pts = points.get(sid, set())
        point = next(iter(pts)) if len(pts) == 1 else None
        if point is None:
            flags.append("no_unambiguous_coordinates")
        if wells is None:
            flags.append("remaining_wells_unknown")
        if recency is None:
            flags.append("no_inspection_history")
        last = None if recency is None else (FEATURE_CUTOFF - dt.timedelta(days=int(recency))).isoformat()
        out.append((sid, rank, None if wells is None else int(wells),
                    point[0] if point else None, point[1] if point else None,
                    last, None if count is None else int(count), None, json.dumps(flags)))
    return out


def feature_rows(db):
    columns = ",".join(ML_FEATURE_COLUMNS)
    return db.execute(f"SELECT {columns} FROM ml_features WHERE dataset_version=? ORDER BY location_id",
                      (DATASET_VERSION,)).fetchall()


def warehouse_provenance(db, path):
    tables = {}
    for table, order in (("ml_features", "location_id"), ("ml_targets", "location_id"),
                         ("ml_splits", "location_id")):
        rows = db.execute(f"SELECT * FROM {table} WHERE dataset_version=? ORDER BY {order}",
                          (DATASET_VERSION,)).fetchall()
        tables[table] = {"rows": len(rows), "content_sha256": rows_sha256(rows)}
    owp = db.execute("SELECT sha256 FROM meta_sources WHERE source_id=?", (OWP_SOURCE,)).fetchone()
    return {"path": str(path), "dataset_version": DATASET_VERSION, "ml_tables": tables,
            "owp_source": {"source_id": OWP_SOURCE, "sha256": owp[0] if owp else None}}


def reference_predictions(warehouse, model_dir, ids):
    """Predictions from the saved CLI against the warehouse, for the server's smoke check."""
    from predict import predict  # loads the trusted local model only when building

    refs = []
    for sid in ids:
        result = predict(warehouse, model_dir, sid)
        refs.append({"location_id": sid, "predicted_category": result["predicted_category"],
                     "official_category": (result["official_observed"] or {}).get("priority_rank")})
    return refs


def build(root=ROOT, output=OUTPUT, warehouse=WAREHOUSE, model_dir=MODEL_DIR):
    root = Path(root)
    output = root / output
    warehouse = warehouse if Path(warehouse).is_absolute() else root / warehouse
    if output.exists():
        raise SystemExit(f"{output} exists; releases are not overwritten")
    db = open_warehouse(warehouse)
    try:
        rows = catalog_rows(db)
        features = feature_rows(db)
        provenance = warehouse_provenance(db, os.path.relpath(warehouse, root))
    finally:
        db.close()
    if not rows or len(rows) != len(features):
        raise SystemExit("Warehouse catalog and feature rows do not match")
    results = json.loads((root / model_dir / "results.json").read_text())
    references = reference_predictions(
        warehouse, root / model_dir,
        list(REFERENCE_SITES) + [sid for category in ("High", "Medium", "Low") for sid in
                                 [r[0] for r in rows if r[1] == category
                                  and r[0] not in REFERENCE_SITES][:REFERENCES_PER_CATEGORY]])
    output.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".release.", dir=output.parent))
    try:
        with sqlite3.connect(work / "serving.sqlite") as out:
            out.executescript(SCHEMA)
            out.executemany("INSERT INTO serving_sites VALUES (?,?,?,?,?,?,?,?,?)", rows)
            out.executemany(f"INSERT INTO ml_features ({','.join(ML_FEATURE_COLUMNS)}) VALUES "
                            f"({','.join('?' for _ in ML_FEATURE_COLUMNS)})", features)
        out.close()
        release = {
            "release_schema": "2",
            "snapshot_id": SNAPSHOT_ID,
            "previous_snapshot_id": None,
            "model_version": MODEL_VERSION,
            "dataset_version": DATASET_VERSION,
            "gis_as_of": "2026-11-08",
            "inspections_as_of": None,
            "files": {
                "serving_database": {"path": os.path.relpath(output / "serving.sqlite", root),
                                     "sha256": sha256(work / "serving.sqlite")},
                "model_bundle": {"path": str(model_dir / "bundle.pkl"), "sha256": results["artifact_sha256"]},
                "model_results": {"path": str(model_dir / "results.json"),
                                  "sha256": sha256(root / model_dir / "results.json")},
            },
            "warehouse": provenance,
            "reference_predictions": references,
            "catalog_sites": len(rows),
            "sites_with_coordinates": sum(r[3] is not None for r in rows),
            "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        }
        (work / "release.json").write_text(json.dumps(release, indent=2) + "\n")
        work.chmod(0o755)  # mkdtemp creates the folder private to the builder
        work.rename(output)
    except BaseException:
        import shutil
        shutil.rmtree(work, ignore_errors=True)
        raise
    return release


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--warehouse", type=Path, default=WAREHOUSE, help="full research warehouse (SQLite)")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    release = build(output=args.output, warehouse=args.warehouse)
    print(json.dumps({k: release[k] for k in ("snapshot_id", "model_version", "catalog_sites",
                                              "sites_with_coordinates")}, indent=2))


if __name__ == "__main__":
    main()
