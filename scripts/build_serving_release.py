"""Build the compact serving release for the read API from the frozen November data.

    uv run --locked python scripts/build_serving_release.py

Writes artifacts/serving/gis_2026_11_08/:
    serving.sqlite   serving_sites: one row per catalog Location ID with official category,
                     remaining wells, coordinates, inspection evidence and quality flags
                     (same table shape as the import handoff in API.md)
    release.json     snapshot and model IDs plus the SHA-256 of every file the server loads

Inputs are only read: the inference SQLite (catalog, features, labels), the saved
latest_v1 model, and the November OWP GIS export for map points. The model is not
retrained. scripts/predict.py (the saved CLI) scores a few reference sites; the
server repeats those predictions at startup as a smoke check.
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
from audit_site_feasibility import dbf  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATABASE = Path("artifacts/submission_2026-11-08/data/inference.sqlite")
MODEL_DIR = Path("artifacts/latest_v1")
OWP = Path("data/raw/colorado_ecmc/2026-11-08/OWP_SHP.ZIP")
OUTPUT = Path("artifacts/serving/gis_2026_11_08")
SNAPSHOT_ID = "gis_2026_11_08"
# The two contract examples plus the first sites of each official category, so the
# startup smoke check covers High, Medium and Low predictions.
REFERENCE_SITES = ("159818", "312749")
REFERENCES_PER_CATEGORY = 3
MODEL_VERSION = "latest_v1-random-forest"
DATASET_VERSION = "latest_v1"
FEATURE_CUTOFF = dt.date(2026, 11, 8)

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
"""


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def site_points(owp_zip):
    """Location ID -> set of distinct valid (lat, lon) points across its OWP rows."""
    points = collections.defaultdict(set)
    for row in dbf(owp_zip):
        if row.get("TypeID") != "Location ID":
            continue
        try:
            lat, lon = float(row["Latitude"]), float(row["Longitude"])
        except (TypeError, ValueError):
            continue
        if math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
            points[row["SiteID"].strip()].add((lat, lon))
    return points


def catalog_rows(database, owp_zip):
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as db:
        rows = db.execute("""
            SELECT f.location_id, t.priority_rank, f.remaining_wells,
                   f.inspection_recency_days, f.recent_inspection_count
            FROM ml_features f
            LEFT JOIN ml_targets t ON t.dataset_version = f.dataset_version AND t.location_id = f.location_id
            WHERE f.dataset_version = ? ORDER BY f.location_id""", (DATASET_VERSION,)).fetchall()
    points = site_points(owp_zip)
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


def reference_predictions(database, model_dir, ids):
    """Predictions from the saved CLI, recorded for the server's startup smoke check."""
    from predict import predict  # loads the trusted local model only when building

    refs = []
    for sid in ids:
        result = predict(database, model_dir, sid)
        refs.append({"location_id": sid, "predicted_category": result["predicted_category"],
                     "official_category": (result["official_observed"] or {}).get("priority_rank")})
    return refs


def build(root=ROOT, output=OUTPUT, database=DATABASE, model_dir=MODEL_DIR, owp=OWP):
    root = Path(root)
    output = root / output
    if output.exists():
        raise SystemExit(f"{output} exists; releases are not overwritten")
    rows = catalog_rows(root / database, root / owp)
    results = json.loads((root / model_dir / "results.json").read_text())
    output.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".release.", dir=output.parent))
    with sqlite3.connect(work / "serving.sqlite") as db:
        db.executescript(SCHEMA)
        db.executemany("INSERT INTO serving_sites VALUES (?,?,?,?,?,?,?,?,?)", rows)
    db.close()
    release = {
        "release_schema": "1",
        "snapshot_id": SNAPSHOT_ID,
        "previous_snapshot_id": None,
        "model_version": MODEL_VERSION,
        "dataset_version": DATASET_VERSION,
        "gis_as_of": "2026-11-08",
        "inspections_as_of": None,
        "files": {
            "serving_database": {"path": os.path.relpath(output / "serving.sqlite", root),
                                 "sha256": sha256(work / "serving.sqlite")},
            "feature_database": {"path": str(database), "sha256": sha256(root / database)},
            "model_bundle": {"path": str(model_dir / "bundle.pkl"), "sha256": results["artifact_sha256"]},
            "model_results": {"path": str(model_dir / "results.json"),
                              "sha256": sha256(root / model_dir / "results.json")},
        },
        "sources": {"owp_gis": {"path": str(owp), "sha256": sha256(root / owp)}},
        "reference_predictions": reference_predictions(
            root / database, root / model_dir,
            list(REFERENCE_SITES) + [sid for category in ("High", "Medium", "Low") for sid in
                                     [r[0] for r in rows if r[1] == category
                                      and r[0] not in REFERENCE_SITES][:REFERENCES_PER_CATEGORY]]),
        "catalog_sites": len(rows),
        "sites_with_coordinates": sum(r[3] is not None for r in rows),
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }
    (work / "release.json").write_text(json.dumps(release, indent=2) + "\n")
    work.chmod(0o755)  # mkdtemp creates the folder private to the builder
    work.rename(output)
    return release


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    release = build(output=args.output)
    print(json.dumps({k: release[k] for k in ("snapshot_id", "model_version", "catalog_sites",
                                              "sites_with_coordinates")}, indent=2))


if __name__ == "__main__":
    main()
