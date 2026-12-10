"""Validate ECMC GIS pairs (OWP + Wells) and compare the open-site catalog between them.

Library for the import worker (see stage_gis_import.py and API.md "Internal import
handoff"). A quick summary is available from the command line:

    uv run --locked python app/server/compare_gis_snapshots.py --base 2026-11-08 --fresh 2026-12-09

Raw files are only read. This module never trains, scores or loads a model; per
ROADMAP.md the November 8, 2026 snapshot stays the training baseline and a newer
pair is an inference-only refresh input.

Site model. In the OWP export a site (TypeID "Location ID") has one site-level row
(OWPStatus Planned/In_Progress/Completed/Federal, carrying rank, score and counts)
plus one row per associated well (OWPStatus Plugged/Unplugged, carrying the API).
Non-empty site-level values must agree across a site's rows. The open catalog is
every site with a Planned/In_Progress row and no Completed/Federal row (2,263 sites
in the November baseline). Coordinates are used only when all of a site's valid OWP
points are one distinct point (2,066 November sites); otherwise they are NULL.

Changes. Material changes use the API.md SiteChange fields: remaining_wells,
well_membership, well_attributes, inspection_records and official_category.
Other source differences (priority score, program status, names, coordinates) are
reported separately and never mark a site as changed.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "data_build"))  # source-file readers
from audit_site_feasibility import api10, dbf, number  # noqa: E402

RAW_ROOT = Path("data/raw/colorado_ecmc")
FILES = {"owp": "OWP_SHP.ZIP", "wells": "WELLS_SHP.ZIP"}
REQUIRED_PARTS = {".dbf", ".shp", ".shx", ".prj"}
ALLOWED_PARTS = REQUIRED_PARTS | {".cpg", ".xml", ".sbn", ".sbx", ".qix"}
MAX_ARCHIVE_BYTES = {"owp": 50 * 2**20, "wells": 200 * 2**20}
MAX_UNPACKED_BYTES = 1024 * 2**20
OWP_FIELDS = {"OWPStatus", "ProjName", "SiteName", "SiteID", "TypeID", "CountUnplu",
              "PrioritySc", "PriorityRk", "BasinName", "Latitude", "Longitude", "APInumber"}
WELL_ATTRIBUTES = ("Spud_Date", "Max_MD", "Max_TVD", "Well_Class", "Ground_Ele", "Facil_Stat", "Stat_Date")
WELL_FIELDS = {"API_County", "API_Seq", "Loc_ID", *WELL_ATTRIBUTES}
SITE_STATUSES = {"Planned", "In_Progress", "Completed", "Federal"}
WELL_STATUSES = {"Plugged", "Unplugged"}
OPEN, CLOSED = {"Planned", "In_Progress"}, {"Completed", "Federal"}
RANKS = ("Low", "Medium", "High")
LOCATION_ID = re.compile(r"^[0-9]{1,12}$")

# API.md / docs/openapi.json SiteChange.field, in report order.
MATERIAL_FIELDS = ("official_category", "remaining_wells", "well_membership",
                   "well_attributes", "inspection_records")
OTHER_FIELDS = ("priority_score", "program_status", "owp_plugged_wells", "owp_unplugged_wells",
                "basin", "project", "site_name", "coordinates")


class ImportRejected(Exception):
    """The fresh pair cannot be staged; the active snapshot must stay in place."""


def location_id(value):
    """Return the Location ID as a string of 1-12 ASCII digits, or None. Never reformatted."""
    value = str(value or "").strip()
    return value if LOCATION_ID.match(value) else None


def owp_api10(value):
    """OWP APInumber '001-05104' -> API10 '0500105104'."""
    parts = str(value or "").strip().split("-")
    return api10(*parts) if len(parts) == 2 else None


def _int_or_none(value):
    parsed = number(value)
    if parsed is None or parsed != int(parsed) or parsed < 0:
        return None
    return int(parsed)


def _point(row):
    try:
        lat, lon = float(row["Latitude"]), float(row["Longitude"])
    except (TypeError, ValueError):
        return None
    if math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
        return lat, lon
    return None


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ------------------------------------------------------------------ validation
def check_pair(folder):
    """Validate one GIS pair on disk before parsing it. Returns per-file info with hashes."""
    errors, info = [], {}
    for key, name in FILES.items():
        path = Path(folder) / name
        if not path.is_file():
            errors.append(f"{name}: missing")
            continue
        size = path.stat().st_size
        if size > MAX_ARCHIVE_BYTES[key]:
            errors.append(f"{name}: {size} bytes exceeds the {MAX_ARCHIVE_BYTES[key]} byte limit")
            continue
        try:
            with zipfile.ZipFile(path) as archive:
                members = archive.infolist()
                bad = archive.testzip()
        except zipfile.BadZipFile:
            errors.append(f"{name}: not a valid zip archive")
            continue
        names = [m.filename for m in members]
        unsafe = [n for n in names if n.startswith("/") or ".." in Path(n).parts or "/" in n.strip("/")]
        parts = [Path(n).suffix.lower() for n in names]
        if bad:
            errors.append(f"{name}: corrupt member {bad}")
        if unsafe:
            errors.append(f"{name}: unexpected folders or paths {unsafe[:3]}")
        if not REQUIRED_PARTS <= set(parts):
            errors.append(f"{name}: missing shapefile parts {sorted(REQUIRED_PARTS - set(parts))}")
        if set(parts) - ALLOWED_PARTS:
            errors.append(f"{name}: unexpected file types {sorted(set(parts) - ALLOWED_PARTS)}")
        if parts.count(".dbf") > 1:
            errors.append(f"{name}: more than one .dbf table")
        if sum(m.file_size for m in members) > MAX_UNPACKED_BYTES:
            errors.append(f"{name}: unpacked size exceeds {MAX_UNPACKED_BYTES} bytes")
        if errors and errors[-1].startswith(name):
            continue
        try:
            first = next(dbf(path), None)
        except (ValueError, StopIteration, UnicodeDecodeError) as exc:
            errors.append(f"{name}: unreadable DBF ({exc})")
            continue
        required = OWP_FIELDS if key == "owp" else WELL_FIELDS
        if first is None:
            errors.append(f"{name}: DBF has no records")
        elif not required <= set(first):
            errors.append(f"{name}: missing fields {sorted(required - set(first))}")
        else:
            info[key] = {"file": name, "path": str(path), "bytes": size, "sha256": sha256(path)}
    if errors:
        raise ImportRejected("; ".join(errors))
    return info


# ------------------------------------------------------------------ site facts
def build_sites(owp_rows, well_rows):
    """Aggregate raw rows into source facts per Location ID.

    Returns (sites, validation_counts, problems). Each problem is
    {"location_id", "issue", "values"?, "blocking": bool}; blocking problems affect
    the open catalog or the keys and must stop an import.
    """
    counts, problems = collections.Counter(), []
    grouped = collections.defaultdict(list)
    for row in owp_rows:
        counts["owp_rows"] += 1
        if row.get("TypeID") != "Location ID":
            counts["owp_rows_other_type"] += 1
            continue
        sid = location_id(row.get("SiteID"))
        if sid is None:
            counts["owp_rows_invalid_location_id"] += 1
            problems.append({"location_id": str(row.get("SiteID", "")), "issue": "invalid Location ID",
                             "blocking": True})
            continue
        if row.get("OWPStatus") not in SITE_STATUSES | WELL_STATUSES:
            problems.append({"location_id": sid, "issue": f"unknown OWPStatus {row.get('OWPStatus')!r}",
                             "blocking": True})
        grouped[sid].append(row)

    linked = collections.defaultdict(set)
    attributes = collections.defaultdict(set)
    for row in well_rows:
        counts["well_rows"] += 1
        raw_loc = str(row.get("Loc_ID") or "").strip()
        api = api10(row.get("API_County"), row.get("API_Seq"))
        if api:
            attributes[api].add("|".join(str(row.get(f) or "").strip() for f in WELL_ATTRIBUTES))
        if not raw_loc:
            counts["well_rows_blank_loc_id"] += 1
            continue
        sid = location_id(raw_loc)
        if sid is None:
            counts["well_rows_invalid_loc_id"] += 1
            problems.append({"location_id": raw_loc, "issue": "invalid Wells Loc_ID", "blocking": True})
            continue
        if api:
            linked[sid].add(api)

    sites = {}
    for sid, rows in grouped.items():
        statuses = {r["OWPStatus"] for r in rows}
        is_open = bool(statuses & OPEN) and not statuses & CLOSED
        site_problems = []

        def one(values, field):
            values = {v for v in values if v not in ("", None)}
            if len(values) > 1:
                site_problems.append({"location_id": sid, "issue": f"conflicting {field}",
                                      "values": sorted(map(str, values)), "blocking": is_open})
                return None
            return next(iter(values), None)

        well_rows_ = [r for r in rows if r["OWPStatus"] in WELL_STATUSES]
        owp_apis = set()
        for r in well_rows_:
            api = owp_api10(r["APInumber"])
            if api:
                owp_apis.add(api)
            elif r["APInumber"]:
                counts["owp_well_rows_unparsed_api"] += 1
        rank = one([r["PriorityRk"] for r in rows], "PriorityRk")
        score = one([number(r["PrioritySc"]) for r in rows], "PrioritySc")
        points = {p for p in map(_point, rows) if p}
        membership = owp_apis | linked.get(sid, set())
        site = {
            "location_id": sid,
            "in_open_catalog": is_open,
            "official_category": rank,
            "remaining_wells": one([_int_or_none(r["CountUnplu"]) for r in rows], "CountUnplu"),
            "well_membership": ";".join(sorted(membership)) or None,
            "well_attributes": ";".join(f"{a}={'/'.join(sorted(attributes[a]))}"
                                        for a in sorted(membership) if attributes.get(a)) or None,
            "priority_score": score,
            "program_status": ";".join(sorted(statuses & SITE_STATUSES)) or None,
            "owp_plugged_wells": sum(r["OWPStatus"] == "Plugged" for r in well_rows_),
            "owp_unplugged_wells": sum(r["OWPStatus"] == "Unplugged" for r in well_rows_),
            "basin": one([r["BasinName"] for r in rows], "BasinName"),
            # A few Location IDs legitimately belong to several plugging projects.
            "project": ";".join(sorted({r["ProjName"] for r in rows if r["ProjName"]})) or None,
            "site_name": one([r["SiteName"] for r in rows], "SiteName"),
            "coordinates": next(iter(points)) if len(points) == 1 else None,
        }
        if rank is not None and rank not in RANKS:
            site_problems.append({"location_id": sid, "issue": f"unknown PriorityRk {rank!r}",
                                  "blocking": is_open})
        if rank in RANKS and score is not None:
            expected = "Low" if score < 45 else "Medium" if score < 65 else "High"
            if not 0 <= score <= 100 or rank != expected:
                site_problems.append({"location_id": sid, "issue": "score/category mismatch",
                                      "values": [str(score), rank], "blocking": is_open})
        if site_problems:
            counts["sites_with_problems"] += 1
            problems.extend(site_problems)
        sites[sid] = site
    counts["sites"] = len(sites)
    counts["open_catalog_sites"] = sum(s["in_open_catalog"] for s in sites.values())
    counts["open_sites_with_single_point"] = sum(
        s["in_open_catalog"] and s["coordinates"] is not None for s in sites.values())
    return sites, dict(sorted(counts.items())), problems


def load_pair(folder):
    folder = Path(folder)
    return build_sites(dbf(folder / FILES["owp"]), dbf(folder / FILES["wells"]))


# ------------------------------------------------------------------ comparison
def _value(site, field):
    value = site[field]
    if field == "coordinates" and value is not None:
        return f"{value[0]},{value[1]}"
    if isinstance(value, float) and value == int(value):
        return int(value)
    return value


def compare_catalogs(base, fresh, inspections_changed=False):
    """Compare the open catalogs of two site-fact maps.

    Returns {"added": [...ids], "removed": [...ids], "changes": [rows], "other_changes": [rows]}.
    `changes` rows use the API.md SiteChange fields; added and removed sites have one
    row each with field None. inspection_records changes need the shared feature
    builder, so a changed inspection source is refused until that is connected.
    """
    if inspections_changed:
        raise ImportRejected("a new inspection extract needs the shared feature builder; "
                             "only GIS refreshes with the carried-forward extract are supported")
    base_open = {k for k, s in base.items() if s["in_open_catalog"]}
    fresh_open = {k for k, s in fresh.items() if s["in_open_catalog"]}
    order = lambda ids: sorted(ids, key=lambda x: (len(x), x))  # noqa: E731
    added, removed = order(fresh_open - base_open), order(base_open - fresh_open)
    changes = [{"location_id": i, "change_type": "added", "field": None, "before": None, "after": None}
               for i in added]
    changes += [{"location_id": i, "change_type": "removed", "field": None, "before": None, "after": None}
                for i in removed]
    other = []
    for sid in order(base_open & fresh_open):
        for field in MATERIAL_FIELDS[:-1]:
            a, b = _value(base[sid], field), _value(fresh[sid], field)
            if a != b:
                changes.append({"location_id": sid, "change_type": "changed", "field": field,
                                "before": a, "after": b})
        for field in OTHER_FIELDS:
            a, b = _value(base[sid], field), _value(fresh[sid], field)
            if a != b:
                other.append({"location_id": sid, "field": field, "before": a, "after": b})
    return {"added": added, "removed": removed, "changes": changes, "other_changes": other}


def summarize(result):
    changed = {c["location_id"] for c in result["changes"] if c["change_type"] == "changed"}
    return {
        "added_sites": len(result["added"]),
        "removed_sites": len(result["removed"]),
        "changed_sites": len(changed),
        "material_field_changes": dict(collections.Counter(
            c["field"] for c in result["changes"] if c["field"]).most_common()),
        "other_field_changes": dict(collections.Counter(
            c["field"] for c in result["other_changes"]).most_common()),
        "other_changes_only_sites": len({c["location_id"] for c in result["other_changes"]} - changed),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Print an open-catalog comparison of two GIS pairs.")
    parser.add_argument("--base", default="2026-11-08")
    parser.add_argument("--fresh", required=True)
    parser.add_argument("--raw-root", type=Path, default=RAW_ROOT)
    args = parser.parse_args(argv)
    try:
        for label in (args.base, args.fresh):
            check_pair(args.raw_root / label)
        base, base_counts, _ = load_pair(args.raw_root / args.base)
        fresh, fresh_counts, problems = load_pair(args.raw_root / args.fresh)
        result = compare_catalogs(base, fresh)
    except ImportRejected as exc:
        print(f"Import rejected: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"open_catalog_sites": {args.base: base_counts["open_catalog_sites"],
                                             args.fresh: fresh_counts["open_catalog_sites"]},
                      **summarize(result),
                      "blocking_problems": sum(p["blocking"] for p in problems)}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
