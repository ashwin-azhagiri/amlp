"""Stage a GIS pair as a candidate directory for inspection: manifest, candidate database, change report.

The server does not read these candidates. It imports uploads through publication.py.

    uv run --locked python app/server/stage_gis_import.py --fresh 2026-12-09

Reads the active base pair and a fresh pair under data/raw/colorado_ecmc/, validates
them, compares their open catalogs and writes a candidate directory:

    data/staging/<snapshot_id>/
        manifest.json      schema_version, snapshot_id, base_snapshot_id, feature_schema_id,
                           as_of, sources (id, sha256, retrieval date, source cutoff)
        candidate.sqlite   serving_sites, site_changes, source_changes_other
        change_report.csv  the same changes, for people

The candidate has no ml_features table; manifest.json lists it under "pending".
Model features for an import are built by snapshot_builder.py.

Inspection evidence comes from the last verified inspection extract, carried forward
unchanged. For sites in the base snapshot it is read from the latest_v1 model features
in the full application database data/amlp.sqlite (docs/DATA_LAYERS.md; same extract,
same 2026-11-08 cutoff); new sites get NULL and a quality flag.

Exit codes: 0 staged, 0 duplicate (nothing new; the base snapshot stays active),
2 rejected (nothing written; the active snapshot stays in place).
No model is loaded and nothing here trains or scores.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_gis_snapshots as cgs  # noqa: E402

SCHEMA_VERSION = "1"
FEATURE_SCHEMA_ID = "latest_v1"
STAGING_ROOT = Path("data/staging")
INTAKE = Path("docs/intake")
DATABASE = Path("data/amlp.sqlite")
FEATURE_DATASET = "latest_v1"
FEATURE_CUTOFF = dt.date(2026, 11, 8)
INSPECTIONS = Path("data/raw/colorado_ecmc/supplied_2026-10/Inspections_csv.zip")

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
CREATE TABLE site_changes(
  location_id TEXT NOT NULL,
  change_type TEXT NOT NULL CHECK (change_type IN ('added','removed','changed')),
  field TEXT CHECK (field IN ('remaining_wells','well_membership','well_attributes',
                              'inspection_records','official_category')),
  before, after,
  CHECK ((change_type = 'changed') = (field IS NOT NULL)),
  UNIQUE (location_id, field)
);
CREATE TABLE source_changes_other(
  location_id TEXT NOT NULL, field TEXT NOT NULL, before, after,
  UNIQUE (location_id, field)
);
"""


def snapshot_id_for(label):
    """'2026-12-09' -> 'gis_2026_12_09', matching the November 'gis_2026_11_08'."""
    return "gis_" + label.replace("-", "_")


def download_records(intake=INTAKE):
    """Map local_path -> download record from docs/intake/*.json."""
    records = {}
    for path in sorted(Path(intake).glob("*.json")):
        try:
            data = json.loads(path.read_text())
        except (ValueError, UnicodeError):
            continue
        for item in data.get("checks", []) if isinstance(data, dict) else []:
            if isinstance(item, dict) and item.get("local_path"):
                records[item["local_path"]] = item
    return records


def _http_date(value):
    try:
        return dt.datetime.strptime(value, "%a, %d %b %Y %H:%M:%S GMT").date().isoformat()
    except (TypeError, ValueError):
        return None


def source_records(label, info, records, inspections_path):
    sources = []
    for key, item in info.items():
        record = records.get(item["path"], {})
        if record.get("sha256") and record["sha256"] != item["sha256"]:
            raise cgs.ImportRejected(f"{item['file']}: bytes differ from the recorded download")
        sources.append({
            "id": f"{key}_gis_{label}",
            "file": item["path"],
            "sha256": item["sha256"],
            "bytes": item["bytes"],
            "source_url": record.get("source_url"),
            "retrieved": (record.get("retrieval_time_utc") or "")[:10] or None,
            "source_cutoff": _http_date(record.get("last_modified")),
        })
    sources.append({
        "id": "inspections_supplied",
        "file": str(inspections_path),
        "sha256": cgs.sha256(inspections_path) if Path(inspections_path).is_file() else None,
        "retrieved": None,
        "source_cutoff": None,
        "carried_forward": True,
        "note": "Last verified inspection extract; export date unknown. Evidence uses the "
                "2026-11-08 feature cutoff.",
    })
    return sources


def base_evidence(database):
    """location_id -> (last_inspection_date, recent_inspection_count) from the base features."""
    if not Path(database).is_file():
        raise cgs.ImportRejected(f"application database {database} not found; build it with the "
                                 "README build commands")
    try:
        with closing(sqlite3.connect(f"file:{Path(database).resolve()}?mode=ro", uri=True)) as db:
            rows = db.execute("SELECT location_id, inspection_recency_days, recent_inspection_count "
                              "FROM ml_features WHERE dataset_version=?", (FEATURE_DATASET,)).fetchall()
    except sqlite3.Error as exc:
        raise cgs.ImportRejected(f"application database {database} has no readable model features: {exc}")
    evidence = {}
    for sid, days, count in rows:
        last = None if days is None else (FEATURE_CUTOFF - dt.timedelta(days=int(days))).isoformat()
        evidence[sid] = (last, None if count is None else int(count))
    return evidence


def serving_rows(sites, evidence):
    rows = []
    for sid in sorted((k for k, s in sites.items() if s["in_open_catalog"]), key=lambda x: (len(x), x)):
        site, flags = sites[sid], []
        point = site["coordinates"]
        if point is None:
            flags.append("no_unambiguous_coordinates")
        if sid in evidence:
            last, count = evidence[sid]
        else:
            last, count = None, None
            flags.append("inspection_evidence_pending_feature_build")
        if site["remaining_wells"] is None:
            flags.append("remaining_wells_unknown")
        rows.append((sid, site["official_category"], site["remaining_wells"],
                     point[0] if point else None, point[1] if point else None,
                     last, count, None, json.dumps(flags)))
    return rows


def write_candidate(directory, manifest, serving, comparison):
    with sqlite3.connect(directory / "candidate.sqlite") as db:
        db.executescript(SCHEMA)
        db.executemany("INSERT INTO serving_sites VALUES (?,?,?,?,?,?,?,?,?)", serving)
        db.executemany("INSERT INTO site_changes VALUES (:location_id,:change_type,:field,:before,:after)",
                       comparison["changes"])
        db.executemany("INSERT INTO source_changes_other VALUES (:location_id,:field,:before,:after)",
                       comparison["other_changes"])
    db.close()
    with (directory / "change_report.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, ["location_id", "change_type", "material", "field", "before", "after"])
        writer.writeheader()
        for row in comparison["changes"]:
            writer.writerow({**row, "material": "yes"})
        for row in comparison["other_changes"]:
            writer.writerow({**row, "change_type": "changed", "material": "no"})
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def stage(base_label, fresh_label, raw_root=cgs.RAW_ROOT, staging_root=STAGING_ROOT, database=DATABASE,
          inspections=INSPECTIONS, intake=INTAKE, base_snapshot_id=None, snapshot_id=None):
    """Validate, compare and stage. Returns a result dict; raises ImportRejected."""
    base_snapshot_id = base_snapshot_id or snapshot_id_for(base_label)
    snapshot_id = snapshot_id or snapshot_id_for(fresh_label)
    try:
        as_of = dt.date.fromisoformat(fresh_label).isoformat()
    except ValueError:
        raise cgs.ImportRejected(f"fresh snapshot folder {fresh_label!r} is not a YYYY-MM-DD date")
    if as_of > dt.date.today().isoformat():
        raise cgs.ImportRejected(f"as-of date {as_of} is in the future")
    base_info = cgs.check_pair(Path(raw_root) / base_label)
    fresh_info = cgs.check_pair(Path(raw_root) / fresh_label)
    if all(base_info[k]["sha256"] == fresh_info[k]["sha256"] for k in cgs.FILES):
        return {"status": "duplicate", "snapshot_id": base_snapshot_id,
                "counts": {"added_sites": 0, "removed_sites": 0, "changed_sites": 0}}

    base, _, _ = cgs.load_pair(Path(raw_root) / base_label)
    fresh, validation, problems = cgs.load_pair(Path(raw_root) / fresh_label)
    blocking = [p for p in problems if p["blocking"]]
    if blocking:
        shown = "; ".join(f"{p['location_id']}: {p['issue']}" for p in blocking[:5])
        raise cgs.ImportRejected(f"{len(blocking)} blocking data problems ({shown})")
    comparison = cgs.compare_catalogs(base, fresh)
    evidence = base_evidence(database)
    base_open = {k for k, s in base.items() if s["in_open_catalog"]}
    if base_open != set(evidence):
        raise cgs.ImportRejected("base pair does not reproduce the active catalog in the application database")
    summary = cgs.summarize(comparison)
    serving = serving_rows(fresh, evidence)
    if not comparison["changes"] and serving == serving_rows(base, evidence):
        return {"status": "duplicate", "snapshot_id": base_snapshot_id,
                "counts": {"added_sites": 0, "removed_sites": 0, "changed_sites": 0}}

    target = Path(staging_root) / snapshot_id
    if target.exists():
        try:
            existing = json.loads((target / "manifest.json").read_text())
        except (OSError, ValueError):
            existing = {}
        staged = {s["sha256"] for s in existing.get("sources", [])[:2]}
        if (existing.get("base_snapshot_id") == base_snapshot_id
                and staged == {fresh_info[k]["sha256"] for k in cgs.FILES}):
            return {"status": "already_staged", "snapshot_id": snapshot_id, "directory": str(target),
                    "counts": existing.get("counts")}
        raise cgs.ImportRejected(f"{target} already holds a different candidate; "
                                 "remove it or choose another snapshot ID")
    records = download_records(intake)
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "snapshot_id": snapshot_id,
        "base_snapshot_id": base_snapshot_id,
        "feature_schema_id": FEATURE_SCHEMA_ID,
        "as_of": as_of,
        "gis_as_of": as_of,
        "inspections_as_of": None,
        "sources": source_records(fresh_label, fresh_info, records, inspections),
        "base_sources": source_records(base_label, base_info, records, inspections)[:2],
        "catalog": {"open_sites": len(serving), "rule": "any Planned/In_Progress row and no "
                    "Completed/Federal row; TypeID 'Location ID'"},
        "counts": {k: summary[k] for k in ("added_sites", "removed_sites", "changed_sites")},
        "material_field_changes": summary["material_field_changes"],
        "other_field_changes": summary["other_field_changes"],
        "validation": validation,
        "warnings": [p for p in problems if not p["blocking"]],
        "pending": ["ml_features: not part of the candidate; built by snapshot_builder.py at import"],
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }
    Path(staging_root).mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f".{snapshot_id}.", dir=staging_root))
    try:
        write_candidate(work, manifest, serving, comparison)
        work.rename(target)  # publish the staging directory in one step
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    return {"status": "staged", "snapshot_id": snapshot_id, "directory": str(target),
            "counts": manifest["counts"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base", default="2026-11-08", help="raw folder of the active snapshot")
    parser.add_argument("--fresh", required=True, help="raw folder of the new GIS pair (YYYY-MM-DD)")
    parser.add_argument("--base-snapshot-id", help="defaults to gis_<base with underscores>")
    parser.add_argument("--snapshot-id", help="defaults to gis_<fresh with underscores>")
    parser.add_argument("--raw-root", type=Path, default=cgs.RAW_ROOT)
    parser.add_argument("--staging-root", type=Path, default=STAGING_ROOT)
    parser.add_argument("--database", type=Path, default=DATABASE,
                        help="full application database with the base snapshot's model features")
    args = parser.parse_args(argv)
    try:
        result = stage(args.base, args.fresh, args.raw_root, args.staging_root, args.database,
                       base_snapshot_id=args.base_snapshot_id, snapshot_id=args.snapshot_id)
    except cgs.ImportRejected as exc:
        print(json.dumps({"status": "rejected", "error": {"code": "invalid_request", "message": str(exc)}},
                         indent=2))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
