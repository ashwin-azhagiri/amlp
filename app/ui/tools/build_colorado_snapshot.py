"""Build the Colorado November snapshot the review UI uses until the API is live.

Reads only the full research warehouse (docs/DATA_LAYERS.md), built by the full
pipeline, plus the saved model. It does not use the compact inference database.

Run from the repository root after building the warehouse:

    uv run --locked python app/ui/tools/build_colorado_snapshot.py

Output: app/ui/data/colorado_gis_2026_11_08.json, in the same shapes as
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
- Site name, county, state, well APIs (site summary) and wells (prediction
  response): the same rules as sam/site-details app/server/serving.py. Display only.
- Official score and inspection summary: app/server/serving.py (site_scores and
  inspection_summary), so they match the live API. Display only.
- Predicted category: the saved classifier, checksum-verified as in
  training/predict.py.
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
for folder in ("app/server", "training", "data_build"):
    sys.path.insert(0, str(ROOT / folder))

from serving import inspection_summary, site_scores  # noqa: E402
from train_ml import FEATURES, matrix  # noqa: E402

DATABASE = ROOT / "data/amlp.sqlite"
ARTIFACT_DIR = ROOT / "artifacts/latest_v1"
OUTPUT = ROOT / "app/ui/data/colorado_gis_2026_11_08.json"

SNAPSHOT_ID = "gis_2026_11_08"
MODEL_VERSION = "latest_v1-random-forest"
CUTOFF = dt.date(2026, 11, 8)
CATEGORIES = {"Low", "Medium", "High"}


def load_model(artifact_dir):
    metadata = json.loads((artifact_dir / "results.json").read_text())
    data = (artifact_dir / "bundle.pkl").read_bytes()
    if hashlib.sha256(data).hexdigest() != metadata["artifact_sha256"]:
        raise ValueError("Artifact checksum mismatch")
    # Trusted local artifact only, as in training/predict.py.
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


# Site and well details follow sam/site-details (app/server/serving.py): display only.
STATE = "Colorado"
MISSING_TEXT = {"", "UNKNOWN", "#N/A", "N/A"}


def clean_text(value):
    """Source text with whitespace collapsed, or None for blanks and placeholders such as UNKNOWN."""
    text = " ".join(str(value or "").split())
    return None if text.upper() in MISSING_TEXT else text


def only_value(values):
    """The single distinct known value, or None when none is known or the sources conflict."""
    found = {v for v in values if v is not None}
    return next(iter(found)) if len(found) == 1 else None


def format_api10(api10):
    """0510340674 -> 05-103-40674, the usual Colorado API display form."""
    return f"{api10[:2]}-{api10[2:5]}-{api10[5:]}" if api10 and len(api10) == 10 else api10


def site_names(db):
    """Location ID -> SiteName from its November OWP rows, None when missing or conflicting."""
    names = {}
    for sid, name in db.execute(
        "SELECT TRIM(SiteID), SiteName FROM raw_ecmc_owp WHERE _raw_source_id='owp_2026' AND TRIM(TypeID)='Location ID'"
    ):
        names.setdefault(sid, set()).add(clean_text(name))
    return {sid: only_value(found) for sid, found in names.items()}


def county_names(db):
    """Three-digit county code (the API county code) -> Colorado county name."""
    counties = {}
    for (record,) in db.execute("SELECT record_json FROM raw_county_boundaries"):
        props = (json.loads(record) or {}).get("properties") or {}
        fips, name = str(props.get("fips") or ""), clean_text(props.get("name"))
        if len(fips) == 5 and fips.startswith("08") and name:
            counties[fips[2:]] = name
    return counties


def site_wells(db):
    """Location ID -> {api10: {well_name, operator, status, county_code}}; disagreeing fields are None."""
    rows = db.execute(
        "SELECT l.location_id, l.api10, o.well_status, o.county_code, w.Well_Name, w.Well_Num, w.Operator "
        "FROM harm_site_well_links l "
        "LEFT JOIN harm_well_observations o ON o.api10=l.api10 AND o.snapshot_id=l.snapshot_id "
        "     AND o.raw_table='raw_ecmc_wells' "
        "LEFT JOIN raw_ecmc_wells w ON w._raw_source_id=o.source_id AND w._raw_row_number=o.raw_row_number "
        "WHERE l.snapshot_id=? AND l.evidence_kind='current_gis_location' AND l.api10 IS NOT NULL",
        (SNAPSHOT_ID,),
    )
    seen = {}
    for sid, api10, status, county_code, name, number, operator in rows:
        well = seen.setdefault(sid, {}).setdefault(api10, {"status": set(), "county_code": set(), "well_name": set(), "operator": set()})
        well["status"].add(clean_text(status))
        well["county_code"].add(clean_text(county_code))
        well["well_name"].add(clean_text(" ".join(filter(None, (clean_text(name), clean_text(number))))))
        well["operator"].add(clean_text(operator))
    return {
        sid: {api10: {field: only_value(values) for field, values in fields.items()} for api10, fields in wells.items()}
        for sid, wells in seen.items()
    }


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
        names, wells_by_site, counties = site_names(db), site_wells(db), county_names(db)
        scores = site_scores(db)
        summaries = {location_id: inspection_summary(db, location_id) for location_id in ids}

    scored = [features[i] for i in ids if i in features]
    predictions = dict(zip((row["location_id"] for row in scored), bundle["classifier"].predict(matrix(scored)))) if scored else {}

    sites, evidence, wells_out = [], {}, {}
    for site in catalog:
        location_id = site["location_id"]
        official = site["priority_rank"] if site["priority_rank"] in CATEGORIES else None
        category = str(predictions.get(location_id))
        category = category if category in CATEGORIES else None
        point = points.get(location_id)
        linked = wells_by_site.get(location_id, {})
        site_wells_list = [
            {"api": format_api10(api10), "well_name": w["well_name"], "operator": w["operator"], "status": w["status"]}
            for api10, w in sorted(linked.items())
        ]
        sites.append({
            "location_id": location_id,
            "remaining_wells": as_int(site["remaining_wells"]),
            "coordinates": {"latitude": point[0], "longitude": point[1]} if point else None,
            "official_category": official,
            "official_score": scores.get(location_id),
            "predicted_category": category,
            "change_status": "no_comparison",
            "review_reasons": [] if official else ["no_official_priority"],
            # Display-only details, as served by sam/site-details.
            "site_name": names.get(location_id),
            "county": counties.get(only_value(w["county_code"] for w in linked.values())),
            "state": STATE,
            "well_apis": [well["api"] for well in site_wells_list],
        })
        wells_out[location_id] = site_wells_list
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
        "wells": wells_out,
        "inspection_summaries": summaries,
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
