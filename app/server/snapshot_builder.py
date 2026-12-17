"""Build a serving snapshot (sites, display details and model inputs) from a raw GIS pair.

The import worker (publication.py) calls build_snapshot() on an uploaded
ECMC pair, OWP_SHP.ZIP and WELLS_SHP.ZIP. It applies the same rules as the full
pipeline (harmonize_core.py, build_ml_dataset.py, serving.py), but reads the pair's
raw files directly, so a new pair needs no database rebuild:

    open catalog, official category,      OWP rows with TypeID 'Location ID', grouped by
    remaining and total wells             norm_id(SiteID); harmonize_core._site_sources rules
    official score, site name,            the same rows; serving.site_scores / site_names /
    coordinates                           site_points rules
    model inputs                          build_ml_dataset.summarize_wells over the pair's
                                          unambiguously attributed wells; training/features.py
                                          over all of a site's wells and its site-file rows;
                                          town distances from the 2020 Census places; and
                                          inspection counts from the extract in data/amlp.sqlite
    wells and county (display only)       the pair's Wells rows linked by Loc_ID;
                                          serving.site_wells rules

Inspections are carried forward: the extract and its 2026-11-08 feature cutoff stay
the same until a newer extract is imported, so predictions change only when GIS
facts change.

Rebuilding the November pair reproduces the stored model inputs, catalog and display
fields exactly (tests/test_refresh.py); publication re-checks the model inputs,
catalog and inspection evidence before every import.
Nothing here trains, scores or reads labels into features.
"""

from __future__ import annotations

import collections
import hashlib
import json
import math
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "data_build"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "training"))
import build_ml_dataset as features_v1  # noqa: E402
import download_census_places as places_source  # noqa: E402
import features as site_features  # noqa: E402
import features_context as context_inputs  # noqa: E402
import features_v3 as model_inputs  # noqa: E402
import inference  # noqa: E402
from audit_site_feasibility import dbf  # noqa: E402
from harmonize_research_db import norm_api, norm_date, norm_id, norm_number  # noqa: E402
from serving import (CATEGORIES, clean_text, connect, county_names, format_api,  # noqa: E402
                     only_value)

OWP_FILE, WELLS_FILE = "OWP_SHP.ZIP", "WELLS_SHP.ZIP"
INSPECTION_CUTOFF = features_v1.CUTOFF.isoformat()
RECENT_START = features_v1.RECENT_START.isoformat()
FEATURES = model_inputs.FEATURES
OPEN, CLOSED = {"Planned", "In_Progress"}, {"Completed", "Federal"}
STATUS = {"in_progress": "In_Progress", "planned": "Planned", "completed": "Completed", "federal": "Federal",
          "plugged": "Plugged", "unplugged": "Unplugged"}
RANK = {"low": "Low", "med": "Medium", "medium": "Medium", "high": "High"}


class BuildError(Exception):
    """The pair or the application database cannot produce a serving snapshot."""


def _text(value):
    value = str(value or "").strip()
    return value or None


def _status(value):
    raw = str(value or "").strip()
    return STATUS.get(raw.lower().replace(" ", "_"), raw or None)


def _count(rows, field):
    """harmonize_core rule: one distinct non-negative integer, otherwise None."""
    raws = [_text(r.get(field)) for r in rows]
    values = {norm_number(v) for v in raws if v is not None}
    bad = any(v is not None and (norm_number(v) is None or norm_number(v) < 0
                                 or norm_number(v) != int(norm_number(v))) for v in raws)
    return next(iter(values)) if len(values) == 1 and not bad else None


def _category(rows):
    raws = [_text(r.get("PriorityRk")) for r in rows]
    values = {RANK.get(v.lower()) for v in raws if v is not None}
    bad = any(v is not None and RANK.get(v.lower()) is None for v in raws)
    return next(iter(values)) if len(values) == 1 and not bad else None


def _score(rows):
    scores = set()
    for r in rows:
        try:
            number = float(str(r.get("PrioritySc") or "").strip())
        except ValueError:
            continue
        if math.isfinite(number) and number == int(number):
            scores.add(int(number))
    return only_value(scores)


def _point(row):
    try:
        lat, lon = float(row.get("Latitude")), float(row.get("Longitude"))
    except (TypeError, ValueError):
        return None
    if math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
        return lat, lon
    return None


def file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _owp_sites(path):
    grouped, by_trimmed = collections.defaultdict(list), collections.defaultdict(list)
    for row in dbf(path):
        if str(row.get("TypeID") or "").strip() != "Location ID":
            continue
        by_trimmed[str(row.get("SiteID") or "").strip()].append(row)
        sid = norm_id(row.get("SiteID"))
        if sid:
            grouped[sid].append(row)
    sites = {}
    for sid, rows in grouped.items():
        statuses = {_status(r.get("OWPStatus")) for r in rows} - {None}
        if not statuses & OPEN or statuses & CLOSED:
            continue
        display_rows = by_trimmed.get(sid, [])  # serving keys names and points by TRIM(SiteID)
        points = {p for p in map(_point, display_rows) if p}
        total, remaining = _count(rows, "CountWells"), _count(rows, "CountUnplu")
        valid_remaining = remaining
        if remaining is not None and total is not None and remaining > total:
            valid_remaining = None  # build_ml_dataset: more remaining than total wells
        model_point, surface, _ = site_features.owp_point_and_surface(display_rows)
        sites[sid] = {
            "total_wells": total,
            "basin": only_value({_text(r.get("BasinName")) for r in rows} - {None}),
            "model_point": model_point,
            "surface_ownership": surface,
            "official_category": _category(rows),
            "official_score": _score(display_rows),
            "site_name": only_value({clean_text(r.get("SiteName")) for r in display_rows}),
            "coordinates": next(iter(points)) if len(points) == 1 else None,
            "remaining_wells": None if valid_remaining is None else int(valid_remaining),
        }
    return sites


def _wells(path, open_ids):
    observations, display = [], collections.defaultdict(lambda: collections.defaultdict(
        lambda: collections.defaultdict(set)))
    api_sites = collections.defaultdict(set)
    for row in dbf(path):
        api, loc = norm_api(row.get("API_County"), row.get("API_Seq")), norm_id(row.get("Loc_ID"))
        if not (api and loc):
            continue
        api_sites[api].add(loc)
        if loc not in open_ids:
            continue
        observations.append({"api10": api, "location_id": loc, "spud_date": norm_date(row.get("Spud_Date")),
                             "measured_depth": norm_number(row.get("Max_MD")),
                             "vertical_depth": norm_number(row.get("Max_TVD")),
                             "ground_elevation": norm_number(row.get("Ground_Ele")),
                             "well_class": _text(row.get("Well_Class")),
                             "well_status": _text(row.get("Facil_Stat")),
                             "status_date": norm_date(row.get("Stat_Date"))})
        well = display[loc][api]
        well["status"].add(clean_text(row.get("Facil_Stat")))
        well["county_code"].add(clean_text(row.get("API_County")))
        well["well_name"].add(clean_text(" ".join(filter(None, (clean_text(row.get("Well_Name")),
                                                                 clean_text(row.get("Well_Num")))))))
        well["operator"].add(clean_text(row.get("Operator")))
    by_site, every_well = collections.defaultdict(list), collections.defaultdict(list)
    for obs in observations:
        every_well[obs["location_id"]].append(obs)
        if len(api_sites[obs["api10"]]) == 1:  # build_ml_dataset: ambiguous wells are excluded
            by_site[obs["location_id"]].append(obs)
    merged = {sid: {api: {k: only_value(v) for k, v in fields.items()} for api, fields in wells.items()}
              for sid, wells in display.items()}
    return by_site, every_well, merged


def _inspections(db, open_ids):
    ambiguous = {r[0] for r in db.execute(
        "SELECT inspection_id FROM harm_site_well_links WHERE evidence_kind='dated_inspection' "
        "AND inspection_id IS NOT NULL GROUP BY inspection_id HAVING COUNT(DISTINCT location_id)>1")}
    found = collections.defaultdict(list)
    for row in db.execute("SELECT inspection_id, location_id, inspection_date FROM harm_inspections"):
        if row["location_id"] in open_ids and row["inspection_id"] not in ambiguous:
            found[row["location_id"]].append(row)
    return found


DERIVED = [name for name in FEATURES if name not in model_inputs.ADDED and name not in features_v1.FEATURES]


def build_snapshot(pair_folder, database):
    """Return {"sites": {location_id: {...}}, "sources": [...], "inspection_cutoff": date}
    for the pair's open catalog.

    Each site has official_category, official_score, site_name, county, coordinates
    ([lat, lon] or None), remaining_wells, wells (display list), features (model
    inputs) and provenance (inspection_ids and linked well APIs).
    """
    folder = Path(pair_folder)
    owp, wells_file = folder / OWP_FILE, folder / WELLS_FILE
    for path in (owp, wells_file):
        if not path.is_file():
            raise BuildError(f"{path.name} is missing")
    try:
        sites = _owp_sites(owp)
        if not sites:
            raise BuildError("the OWP file has no open sites")
        if any(s["official_category"] not in (None, *CATEGORIES) for s in sites.values()):
            raise BuildError("unknown official category")
        attributed, every_well, display = _wells(wells_file, set(sites))
    except (ValueError, KeyError, UnicodeDecodeError) as exc:
        raise BuildError(f"unreadable GIS files: {exc}")
    try:
        with closing(connect(database)) as db:
            inspections = _inspections(db, set(sites))
            counties = county_names(db)
            actions, spills, _ = site_features.inspection_documents(db, INSPECTION_CUTOFF, RECENT_START)
    except (sqlite3.Error, ValueError) as exc:
        raise BuildError(f"application database unreadable: {exc}")

    located = [sid for sid in sorted(sites) if sites[sid]["model_point"]]
    town = context_inputs.town_features([sites[sid]["model_point"] for sid in located], places_source.load()) if located else {}
    distances = {sid: {k: float(town[k][i]) for k in ("distance_to_nearest_place_km", "distance_to_nearest_city_km")}
                 for i, sid in enumerate(located)}
    cutoff = features_v1.CUTOFF
    out = {}
    for sid in sorted(sites):
        site = sites[sid]
        values, _ = features_v1.summarize_wells(attributed.get(sid, []))
        history, inspection_ids = features_v1.inspection_features(inspections.get(sid, []))
        values.update(history)
        values["remaining_wells"] = site["remaining_wells"]
        values.update(dict.fromkeys(model_inputs.ADDED + DERIVED, None))
        values.update(site_features.well_values(every_well.get(sid, []), cutoff) if every_well.get(sid) else {})
        values.update(source_total_wells=site["total_wells"], basin=site["basin"],
                      surface_ownership=site["surface_ownership"], **distances.get(sid, {}))
        if history["inspection_recency_days"] is not None:
            values.update(corrective_action_documents_3y=len(actions.get(sid, ())),
                          spill_documents_all_history=len(spills.get(sid, ())))
        linked = display.get(sid, {})
        wells = [{"api": format_api(api), "well_name": w["well_name"], "operator": w["operator"],
                  "status": w["status"]} for api, w in sorted(linked.items())]
        point = site["coordinates"]
        out[sid] = {
            "official_category": site["official_category"],
            "official_score": site["official_score"],
            "site_name": site["site_name"],
            "county": counties.get(only_value(w["county_code"] for w in linked.values())),
            "coordinates": [point[0], point[1]] if point else None,
            "remaining_wells": site["remaining_wells"],
            "wells": wells,
            "features": {name: values[name] for name in FEATURES},
            "provenance": {"inspection_ids": inspection_ids,
                           "well_apis": sorted({o["api10"] for o in attributed.get(sid, [])})},
        }
    sources = [{"kind": kind, "file": path.name, "sha256": file_sha256(path), "bytes": path.stat().st_size}
               for kind, path in (("gis_owp", owp), ("gis_wells", wells_file))]
    return {"sites": out, "sources": sources, "inspection_cutoff": INSPECTION_CUTOFF}


def check_baseline_parity(database, baseline_pair, dataset_version="latest_v1"):
    """Raise BuildError unless rebuilding the baseline pair reproduces the stored model inputs."""
    built = build_snapshot(baseline_pair, database)["sites"]
    try:
        stored = {r["location_id"]: r for r in inference.features(database)}
        with closing(connect(database)) as db:
            provenance = {r["location_id"]: r["provenance_json"] for r in db.execute(
                "SELECT location_id, provenance_json FROM ml_features WHERE dataset_version=?", (dataset_version,))}
    except (sqlite3.Error, ValueError) as exc:
        raise BuildError(f"application database unreadable: {exc}")
    if set(built) != set(stored):
        raise BuildError("rebuilding the baseline pair does not reproduce the baseline catalog")
    for sid, site in built.items():
        for name in FEATURES:
            a, b = site["features"][name], stored[sid][name]
            same = a == b or (isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(float(a) - float(b)) < 1e-9)
            if not same:
                raise BuildError(f"rebuilding the baseline pair changes {name} for site {sid}: {a!r} != {b!r}")
        if json.loads(provenance[sid]).get("inspection_ids", []) != site["provenance"]["inspection_ids"]:
            raise BuildError(f"rebuilding the baseline pair changes the inspection evidence for site {sid}")
    return len(built)
