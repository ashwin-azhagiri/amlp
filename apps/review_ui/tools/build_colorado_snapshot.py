"""Build the Colorado November snapshot the review UI uses until the API is live.

Reads only the full research warehouse (docs/DATA_LAYERS.md), built by the full
pipeline, plus the saved model. It does not use the compact inference database.

Run from the repository root after building the warehouse:

    uv run --locked python apps/review_ui/tools/build_colorado_snapshot.py

Output: apps/review_ui/data/colorado_gis_2026_11_08.json, in the same shapes as
the v1 API (API.md): site summaries for the export and per-site evidence for
the prediction route. It is a frontend fixture, not a serving release. The live
API (?api=live) replaces it once the backend is running.

Sources in the warehouse, as listed under "Application database" in API.md:
- Open catalog, official priority and remaining wells:
  research_current_open_sites for snapshot gis_2026_11_08.
- Coordinates: raw_ecmc_owp rows with _raw_source_id 'owp_2026', trimmed
  TypeID 'Location ID' and trimmed SiteID = location_id. A site gets a point
  only when those rows have exactly one distinct valid pair; otherwise null.
- Model inputs and inspection evidence: ml_features for dataset_version
  'latest_v1'.
- Site name: raw_ecmc_owp SiteName for the same rows (null if missing or conflicting).
- Well APIs: harm_site_well_links current_gis_location links for gis_2026_11_08,
  shown as 05-CCC-SSSSS. site_name and well_apis are not in the v1 OpenAPI yet.
- Predicted category: the saved classifier, checksum-verified as in
  scripts/predict.py.
"""

import argparse
import datetime as dt
import hashlib
import json
import math
import pickle
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from train_ml import FEATURES, matrix  # noqa: E402

DATABASE = ROOT / "data/amlp.sqlite"
ARTIFACT_DIR = ROOT / "artifacts/latest_v1"
OUTPUT = ROOT / "apps/review_ui/data/colorado_gis_2026_11_08.json"

SNAPSHOT_ID = "gis_2026_11_08"
MODEL_VERSION = "latest_v1-random-forest"
CUTOFF = dt.date(2026, 11, 8)
CATEGORIES = {"Low", "Medium", "High"}


def load_model(artifact_dir):
    metadata = json.loads((artifact_dir / "results.json").read_text())
    data = (artifact_dir / "bundle.pkl").read_bytes()
    if hashlib.sha256(data).hexdigest() != metadata["artifact_sha256"]:
        raise ValueError("Artifact checksum mismatch")
    # Trusted local artifact only, as in scripts/predict.py.
    bundle = pickle.loads(data)
    if bundle["features"] != FEATURES:
        raise ValueError("Unsupported feature contract")
    return bundle


def site_points(db, catalog_ids):
    """Location ID -> (lat, lon) when exactly one distinct valid pair exists, else None."""
    rows = db.execute(
        """SELECT TRIM(SiteID) AS location_id, Latitude AS lat, Longitude AS lon
           FROM raw_ecmc_owp
           WHERE _raw_source_id = 'owp_2026' AND TRIM(TypeID) = 'Location ID'"""
    )
    points = {}
    for row in rows:
        if row["location_id"] not in catalog_ids:
            continue
        try:
            lat, lon = float(row["lat"]), float(row["lon"])
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(lat) and math.isfinite(lon)):
            continue
        if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
            continue
        points.setdefault(row["location_id"], set()).add((lat, lon))
    return {site: next(iter(found)) if len(found) == 1 else None for site, found in points.items()}


def site_names(db, catalog_ids):
    """Location ID -> source site name, or None when missing or conflicting (API.md)."""
    names = {}
    for row in db.execute(
        """SELECT TRIM(SiteID) AS location_id, TRIM(SiteName) AS name FROM raw_ecmc_owp
           WHERE _raw_source_id = 'owp_2026' AND TRIM(TypeID) = 'Location ID'"""
    ):
        if row["location_id"] in catalog_ids and row["name"]:
            names.setdefault(row["location_id"], set()).add(row["name"])
    return {site: next(iter(found)) if len(found) == 1 else None for site, found in names.items()}


def format_api10(api10):
    """0510340674 -> 05-103-40674, the usual Colorado API display form."""
    return f"{api10[:2]}-{api10[2:5]}-{api10[5:]}" if api10 and len(api10) == 10 else api10


def well_apis(db, catalog_ids):
    """Location ID -> sorted well APIs linked in the November GIS snapshot."""
    apis = {}
    for row in db.execute(
        """SELECT location_id, api10 FROM harm_site_well_links
           WHERE snapshot_id = ? AND evidence_kind = 'current_gis_location' AND api10 IS NOT NULL""",
        (SNAPSHOT_ID,),
    ):
        if row["location_id"] in catalog_ids:
            apis.setdefault(row["location_id"], set()).add(format_api10(row["api10"]))
    return {site: sorted(found) for site, found in apis.items()}


def as_int(value):
    return None if value is None else int(value)


def build(database=DATABASE, artifact_dir=ARTIFACT_DIR):
    database, artifact_dir = Path(database), Path(artifact_dir)
    if not database.exists():
        raise FileNotFoundError(f"{database} not found. Build it with the full pipeline in docs/DATA_LAYERS.md.")
    bundle = load_model(artifact_dir)
    version = bundle["dataset_version"]

    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        catalog = db.execute(
            """SELECT location_id, remaining_wells, priority_rank
               FROM research_current_open_sites WHERE snapshot_id=? ORDER BY location_id""",
            (SNAPSHOT_ID,),
        ).fetchall()
        if not catalog:
            raise ValueError(f"research_current_open_sites has no rows for {SNAPSHOT_ID}")
        ids = [row["location_id"] for row in catalog]
        if len(ids) != len(set(ids)):
            raise ValueError("Catalog has duplicate location IDs")
        features = {
            row["location_id"]: row
            for row in db.execute("SELECT * FROM ml_features WHERE dataset_version=?", (version,))
        }
        points = site_points(db, set(ids))
        names = site_names(db, set(ids))
        apis = well_apis(db, set(ids))

    scored = [features[i] for i in ids if i in features]
    predictions = dict(zip((row["location_id"] for row in scored), bundle["classifier"].predict(matrix(scored)))) if scored else {}

    sites, evidence = [], {}
    for site in catalog:
        location_id = site["location_id"]
        official = site["priority_rank"] if site["priority_rank"] in CATEGORIES else None
        category = str(predictions.get(location_id))
        category = category if category in CATEGORIES else None
        point = points.get(location_id)
        sites.append({
            "location_id": location_id,
            "remaining_wells": as_int(site["remaining_wells"]),
            "coordinates": {"latitude": point[0], "longitude": point[1]} if point else None,
            "official_category": official,
            "predicted_category": category,
            "change_status": "no_comparison",
            "review_reasons": [] if official else ["no_official_priority"],
            # Not in the v1 OpenAPI yet (proposed to the backend); the UI shows
            # them when present and ignores their absence.
            "site_name": names.get(location_id),
            "well_apis": apis.get(location_id, []),
        })
        row = features.get(location_id)
        recency = row["inspection_recency_days"] if row else None
        evidence[location_id] = {
            "last_inspection_date": None if recency is None else (CUTOFF - dt.timedelta(days=int(recency))).isoformat(),
            "inspection_count_3y": as_int(row["recent_inspection_count"]) if row else None,
            "source_url": None,
        }

    return {
        "export": {
            "snapshot_id": SNAPSHOT_ID,
            "previous_snapshot_id": None,
            "model_version": MODEL_VERSION,
            "gis_as_of": CUTOFF.isoformat(),
            "inspections_as_of": None,
            "items": sites,
        },
        "evidence": evidence,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database", type=Path, default=DATABASE, help="Full research warehouse (default data/amlp.sqlite)")
    parser.add_argument("--artifact-dir", type=Path, default=ARTIFACT_DIR, help="Saved model (default artifacts/latest_v1)")
    args = parser.parse_args()
    snapshot = build(args.database, args.artifact_dir)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(snapshot, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
    items = snapshot["export"]["items"]
    pinned = sum(1 for site in items if site["coordinates"])
    unranked = sum(1 for site in items if site["official_category"] is None)
    print(f"Wrote {OUTPUT.relative_to(ROOT)}: {len(items)} sites, {pinned} with a map point, {unranked} without an official category")


if __name__ == "__main__":
    main()
