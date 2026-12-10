"""Answer the read API (API.md) from the full application database, without HTTP code.

The backend reads data/amlp.sqlite (docs/DATA_LAYERS.md, built with the onboarding
commands) read-only, following API.md "Application database":

    catalog and official priority                 research_current_open_sites (gis_2026_11_08)
    remaining wells                                the validated count in ml_features (the source
                                                   count with invalid values, e.g. more remaining
                                                   than total wells, kept as null)
    map coordinates                                raw_ecmc_owp, source owp_2026, one distinct
                                                   valid point per Location ID or null
    site name                                      raw_ecmc_owp SiteName, same rows; null when
                                                   missing or conflicting
    wells (API, name, operator, status), county    harm_site_well_links (November GIS links) ->
                                                   harm_well_observations (same snapshot) -> its
                                                   raw_ecmc_wells row; county name from the well
                                                   API county code via raw_county_boundaries
                                                   (display only: never model inputs)
    official score                                 raw_ecmc_owp PrioritySc, same rows; null when
                                                   missing or conflicting (display only: the
                                                   score is the source of the target)
    inspection evidence                            harm_inspections rows named in the site's
                                                   latest_v1 feature provenance, with the
                                                   feature cutoff and 3-year window
    inspection history and findings                every harm_inspections row of the site and its
                                                   harm_inspection_children rows that carry a
                                                   result, comment, action, due date or amount
                                                   (display only, no feature cutoff)
    model inputs                                   ml_features, dataset_version latest_v1

Loading checks the pipeline state, the frozen dataset and its snapshot, the saved
model's checksum and feature contract, and that catalog, labels and feature rows
agree. It scores every catalog site once with the saved classifier and repeats a few
sites with training/predict.py on the same database as a parity smoke check. Any
failure raises ReleaseError; the server then tries its fallback or reports itself
unavailable. Reasons are logged, never sent to clients.
"""

from __future__ import annotations

import collections
import hashlib
import json
import math
import pickle
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "training"))  # the model code
from build_ml_dataset import CUTOFF, RECENT_START, SNAPSHOT, parse_date  # noqa: E402
from train_ml import FEATURES, matrix  # noqa: E402

DATASET_VERSION = "latest_v1"
MODEL_VERSION = "latest_v1-random-forest"
OWP_SOURCE = "owp_2026"
GIS_AS_OF = "2026-11-08"
LOCATION_ID = re.compile(r"^[0-9]{1,12}$")
CATEGORIES = ("Low", "Medium", "High")
QUEUE_ORDER = {"High": 0, "Medium": 1, "Low": 2}
DEFAULT_LIMIT, MAX_LIMIT, MAX_OFFSET = 25, 100, 100000
# Parity smoke check: the two contract examples plus the first sites of each official
# category, so High, Medium and Low predictions are all compared with the saved CLI.
REFERENCE_SITES = ("159818", "312749")
REFERENCES_PER_CATEGORY = 2
# Display-only site and well details. They are read for people, not for the model:
# Release checks that none of them is a model feature.
STATE = "Colorado"
STATE_FIPS = "08"
DISPLAY_ONLY_FIELDS = ("site_name", "county", "state", "well_apis", "wells", "api", "well_name", "operator",
                       "status", "official_score", "inspection_summary", "inspections", "findings",
                       "result_code", "corrective_action", "well_statuses")
MISSING_TEXT = {"", "UNKNOWN", "#N/A", "N/A"}
# Inspection history pages (GET /api/v1/sites/{id}/inspections), newest first.
DEFAULT_INSPECTION_LIMIT, MAX_INSPECTION_LIMIT = 10, 20
# A finding row is shown only when it says something: a result code, comment, corrective
# action, due date or amount. Checklist rows that only name an item are left out.
FINDING_HAS_CONTENT = ("COALESCE(NULLIF(TRIM(c.status_raw), ''), NULLIF(TRIM(c.corrective_action_raw), ''), "
                       "NULLIF(TRIM(c.comments_raw), ''), NULLIF(TRIM(c.amount_raw), ''), c.due_date) IS NOT NULL")
# wellnamestatuses rows carry the well's status at the inspection, not an inspection result.
WELL_STATUS_KIND = "wellnamestatuses"


class ReleaseError(Exception):
    """The database and model cannot be served."""


class RequestError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def connect(database):
    """Read-only connection; raises sqlite3.Error if the file is missing or unreadable."""
    path = Path(database).resolve()
    if not path.is_file():
        raise sqlite3.OperationalError(f"database not found: {path}")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def load_model(model_dir):
    model_dir = Path(model_dir)
    try:
        results = json.loads((model_dir / "results.json").read_text())
        data = (model_dir / "bundle.pkl").read_bytes()
    except (OSError, ValueError) as exc:
        raise ReleaseError(f"model files unreadable: {exc}")
    if hashlib.sha256(data).hexdigest() != results.get("artifact_sha256"):
        raise ReleaseError("model bundle checksum does not match results.json")
    if results.get("preferred_category_path") != "classifier":
        raise ReleaseError("unsupported preferred category path")
    bundle = pickle.loads(data)  # trusted local bundle, verified against results.json above
    if bundle.get("features") != FEATURES:
        raise ReleaseError("model feature contract does not match train_ml.FEATURES")
    if bundle.get("dataset_version") != DATASET_VERSION:
        raise ReleaseError("model dataset version does not match the served dataset")
    return bundle


def check_database(db):
    """Raise ReleaseError unless the database holds the complete, frozen November baseline."""
    try:
        state = dict(db.execute("SELECT key, value FROM meta_pipeline_state").fetchall())
        registry = db.execute("SELECT build_status, source_snapshot_ids_json, feature_definition_json "
                              "FROM ml_dataset_registry WHERE dataset_version=?", (DATASET_VERSION,)).fetchone()
    except sqlite3.Error as exc:
        raise ReleaseError(f"database is not an application database: {exc}")
    if any(state.get(k) != "complete" for k in ("raw", "harmonized", "ml")):
        raise ReleaseError(f"database pipeline is incomplete: {state}")
    if registry is None or registry["build_status"] != "frozen":
        raise ReleaseError(f"database has no frozen {DATASET_VERSION} dataset")
    if SNAPSHOT not in json.loads(registry["source_snapshot_ids_json"]) or \
            json.loads(registry["feature_definition_json"]).get("snapshot_id") != SNAPSHOT:
        raise ReleaseError("feature dataset does not use the served snapshot")


def site_points(db):
    """Location ID -> distinct valid (lat, lon) points across its November OWP rows."""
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
    return points


def clean_text(value):
    """Source text with whitespace collapsed, or None for blanks and placeholders such as UNKNOWN."""
    text = " ".join(str(value or "").split())
    return None if text.upper() in MISSING_TEXT else text


def format_api(api10):
    """0510340674 -> 05-103-40674, the usual Colorado well API display form."""
    return f"{api10[:2]}-{api10[2:5]}-{api10[5:]}" if api10 and len(api10) == 10 else api10


def only_value(values):
    """The single distinct known value, or None when none is known or the sources conflict."""
    found = {v for v in values if v is not None}
    return next(iter(found)) if len(found) == 1 else None


def site_names(db):
    """Location ID -> SiteName from its November OWP rows, None when missing or conflicting."""
    names = collections.defaultdict(set)
    query = ("SELECT TRIM(SiteID), SiteName FROM raw_ecmc_owp "
             "WHERE _raw_source_id=? AND TRIM(TypeID)='Location ID'")
    for sid, name in db.execute(query, (OWP_SOURCE,)):
        names[sid].add(clean_text(name))
    return {sid: only_value(found) for sid, found in names.items()}


def county_names(db):
    """Three-digit county code (the API county code) -> Colorado county name."""
    counties = {}
    for (record,) in db.execute("SELECT record_json FROM raw_county_boundaries"):
        props = (json.loads(record) or {}).get("properties") or {}
        fips, name = str(props.get("fips") or ""), clean_text(props.get("name"))
        if len(fips) == 5 and fips.startswith(STATE_FIPS) and name:
            counties[fips[2:]] = name
    return counties


def site_wells(db):
    """Location ID -> {api10: {well_name, operator, status, county_code}} for its November GIS wells.

    Duplicate well rows are merged; a field whose rows disagree is None.
    """
    rows = db.execute(
        "SELECT l.location_id, l.api10, o.well_status, o.county_code, w.Well_Name, w.Well_Num, w.Operator "
        "FROM harm_site_well_links l "
        "LEFT JOIN harm_well_observations o ON o.api10=l.api10 AND o.snapshot_id=l.snapshot_id "
        "     AND o.raw_table='raw_ecmc_wells' "
        "LEFT JOIN raw_ecmc_wells w ON w._raw_source_id=o.source_id AND w._raw_row_number=o.raw_row_number "
        "WHERE l.snapshot_id=? AND l.evidence_kind='current_gis_location' AND l.api10 IS NOT NULL",
        (SNAPSHOT,))
    seen = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(set)))
    for sid, api10, status, county_code, name, number, operator in rows:
        well = seen[sid][api10]
        well["status"].add(clean_text(status))
        well["county_code"].add(clean_text(county_code))
        well["well_name"].add(clean_text(" ".join(filter(None, (clean_text(name), clean_text(number))))))
        well["operator"].add(clean_text(operator))
    return {sid: {api10: {field: only_value(values) for field, values in fields.items()}
                  for api10, fields in wells.items()}
            for sid, wells in seen.items()}


def inspection_evidence(db, provenance_json):
    """Last eligible inspection date and 3-year document count, as the features define them."""
    try:
        ids = json.loads(provenance_json or "{}").get("inspection_ids") or []
    except ValueError:
        ids = []
    dates = {}
    for start in range(0, len(ids), 500):  # stay under SQLite's parameter limit
        chunk = ids[start:start + 500]
        rows = db.execute(f"SELECT inspection_id, inspection_date FROM harm_inspections "
                          f"WHERE location_id IS NOT NULL AND inspection_id IN ({','.join('?' * len(chunk))})",
                          chunk)
        for inspection_id, value in rows:
            day = parse_date(value)
            if day and day <= CUTOFF:
                dates[inspection_id] = day
    if not dates:
        return {"last_inspection_date": None, "inspection_count_3y": None, "source_url": None}
    return {"last_inspection_date": max(dates.values()).isoformat(),
            "inspection_count_3y": sum(day >= RECENT_START for day in dates.values()),
            "source_url": None}


def site_scores(db):
    """Location ID -> official numeric priority score from its November OWP rows, None when
    missing, non-numeric or conflicting."""
    scores = collections.defaultdict(set)
    query = ("SELECT TRIM(SiteID), TRIM(PrioritySc) FROM raw_ecmc_owp "
             "WHERE _raw_source_id=? AND TRIM(TypeID)='Location ID'")
    for sid, value in db.execute(query, (OWP_SOURCE,)):
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(number) and number == int(number):
            scores[sid].add(int(number))
    return {sid: only_value(found) for sid, found in scores.items()}


def inspection_summary(db, location_id):
    """Counts over the site's whole inspection history (no feature cutoff), for display."""
    count, first, last = db.execute(
        "SELECT COUNT(*), MIN(inspection_date), MAX(inspection_date) FROM harm_inspections WHERE location_id=?",
        (location_id,)).fetchone()
    findings, results = {}, {}
    rows = db.execute(
        f"SELECT c.record_kind, TRIM(c.status_raw) FROM harm_inspection_children c "
        f"JOIN harm_inspections i ON i.inspection_id=c.inspection_id AND i.location_id=c.location_id "
        f"WHERE c.location_id=? AND {FINDING_HAS_CONTENT}", (location_id,))
    for kind, code in rows:
        if kind == WELL_STATUS_KIND:
            continue  # the well's status at the inspection, not a finding
        findings[kind] = findings.get(kind, 0) + 1
        if code:
            results[code] = results.get(code, 0) + 1
    return {"inspection_count": count, "first_inspection_date": first, "last_inspection_date": last,
            "finding_counts": dict(sorted(findings.items())), "result_counts": dict(sorted(results.items()))}


def finding(row):
    return {"kind": row["record_kind"], "item": clean_text(row["description_raw"]),
            "result_code": clean_text(row["status_raw"]), "comment": clean_text(row["comments_raw"]),
            "corrective_action": clean_text(row["corrective_action_raw"]), "due_date": row["due_date"],
            "amount": clean_text(row["amount_raw"]), "well_api": format_api(row["api10"])}


def reference_ids(summaries):
    ids = [i for i in REFERENCE_SITES if i in summaries]
    for category in ("High", "Medium", "Low"):
        ids += [i for i in sorted(summaries) if summaries[i]["official_category"] == category
                and i not in ids][:REFERENCES_PER_CATEGORY]
    return ids


class Release:
    """A validated catalog and the saved model: the November baseline from the full database,
    or a snapshot published by an import (publication.py)."""

    def __init__(self, database, model_dir, snapshot=None):
        self.database, self.model_dir = Path(database).resolve(), Path(model_dir).resolve()
        self.snapshot_id, self.previous_snapshot_id = SNAPSHOT, None
        self.model_version, self.gis_as_of, self.inspections_as_of = MODEL_VERSION, GIS_AS_OF, None
        if set(DISPLAY_ONLY_FIELDS) & set(FEATURES):
            raise ReleaseError("display-only site details must not be model features")
        bundle = load_model(self.model_dir)
        if snapshot is not None:
            self._load_published(snapshot, bundle)
            return
        try:
            with closing(connect(self.database)) as db:
                check_database(db)
                catalog = db.execute("SELECT location_id, priority_rank, remaining_wells "
                                     "FROM research_current_open_sites WHERE snapshot_id=? ORDER BY location_id",
                                     (SNAPSHOT,)).fetchall()
                features = db.execute("SELECT * FROM ml_features WHERE dataset_version=? ORDER BY location_id",
                                      (DATASET_VERSION,)).fetchall()
                targets = dict(db.execute("SELECT location_id, priority_rank FROM ml_targets "
                                          "WHERE dataset_version=?", (DATASET_VERSION,)).fetchall())
                points = site_points(db)
                names, wells_by_site, counties = site_names(db), site_wells(db), county_names(db)
                scores = site_scores(db)
        except (sqlite3.Error, ValueError) as exc:
            raise ReleaseError(f"database unreadable: {exc}")

        ids = [r["location_id"] for r in catalog]
        if not ids or len(ids) != len(set(ids)) or not all(LOCATION_ID.match(i or "") for i in ids):
            raise ReleaseError("catalog Location IDs are missing, invalid or duplicated")
        if set(ids) != {r["location_id"] for r in features} or len(features) != len(ids):
            raise ReleaseError("catalog and feature rows do not cover the same sites")
        official = {r["location_id"]: r["priority_rank"] for r in catalog}
        if any(official[i] not in (None, *CATEGORIES) for i in ids):
            raise ReleaseError("unknown official category in catalog")
        if any(official.get(i) != rank for i, rank in targets.items()):
            raise ReleaseError("catalog official priorities differ from the training targets")

        valid_wells = {r["location_id"]: r["remaining_wells"] for r in features}
        rows = {}
        for r in catalog:
            sid, pts = r["location_id"], points.get(r["location_id"], set())
            linked = wells_by_site.get(sid, {})
            wells = valid_wells[sid]
            rows[sid] = {
                "site_name": names.get(sid),
                "county": counties.get(only_value(w["county_code"] for w in linked.values())),
                "wells": [{"api": format_api(api10), "well_name": w["well_name"],
                           "operator": w["operator"], "status": w["status"]}
                          for api10, w in sorted(linked.items())],
                "remaining_wells": None if wells is None else int(wells),
                "coordinates": next(iter(pts)) if len(pts) == 1 else None,
                "official_category": official[sid],
                "official_score": scores.get(sid),
                # The November baseline has no earlier published inventory to compare with.
                "change_status": "no_comparison",
                "changes": [],
            }
        self._finish(rows, features, {r["location_id"]: r["provenance_json"] for r in features}, bundle)
        self._smoke_check()

    def _load_published(self, snapshot, bundle):
        """Serve a snapshot written by publication.py; inspection records stay in the database."""
        try:
            if snapshot.get("model_version") != MODEL_VERSION or snapshot.get("feature_schema") != FEATURES:
                raise ReleaseError("published snapshot was built for a different model or feature schema")
            sites = snapshot["sites"]
            self.snapshot_id = snapshot["snapshot_id"]
            self.previous_snapshot_id = snapshot.get("previous_snapshot_id")
            self.gis_as_of, self.inspections_as_of = snapshot["gis_as_of"], snapshot.get("inspections_as_of")
            ids = list(sites)
            if not ids or len(ids) != len(set(ids)) or not all(LOCATION_ID.match(i or "") for i in ids):
                raise ReleaseError("published Location IDs are missing, invalid or duplicated")
            if any(s["official_category"] not in (None, *CATEGORIES) for s in sites.values()):
                raise ReleaseError("unknown official category in published snapshot")
            if any(s["change_status"] not in ("new", "changed", "unchanged") for s in sites.values()):
                raise ReleaseError("unknown change status in published snapshot")
            with closing(connect(self.database)) as db:
                check_database(db)  # inspection records are still read from it
            rows = {sid: {**{k: s[k] for k in ("site_name", "county", "wells", "remaining_wells",
                                                "official_category", "official_score", "change_status",
                                                "changes")},
                          "coordinates": tuple(s["coordinates"]) if s["coordinates"] else None}
                    for sid, s in sites.items()}
            features = [{"location_id": sid, **sites[sid]["features"]} for sid in sorted(sites)]
            provenance = {sid: json.dumps(s["provenance"]) for sid, s in sites.items()}
        except (KeyError, TypeError, AttributeError, sqlite3.Error) as exc:
            raise ReleaseError(f"published snapshot unreadable: {exc!r}")
        self._finish(rows, features, provenance, bundle)
        self.reference_ids = []  # parity with the saved CLI is checked for the baseline at publication

    def _finish(self, rows, features, provenance, bundle):
        """Score every site with the saved classifier and build the served summaries and queues."""
        predicted = bundle["classifier"].predict(matrix(features))
        prediction = {r["location_id"]: str(p) for r, p in zip(features, predicted)}
        if set(prediction) != set(rows) or any(p not in CATEGORIES for p in prediction.values()):
            raise ReleaseError("classifier output does not cover the catalog with known categories")
        self._provenance = provenance
        self._summaries, self._wells, self._changes = {}, {}, {}
        for sid, row in rows.items():
            point = row["coordinates"]
            self._wells[sid] = row["wells"]
            self._changes[sid] = row["changes"]
            reasons = [] if row["official_category"] else ["no_official_priority"]
            if row["change_status"] == "new":
                reasons.append("new_site")
            elif row["change_status"] == "changed":
                reasons.append("data_changed")
            self._summaries[sid] = {
                "location_id": sid,
                "site_name": row["site_name"],
                "county": row["county"],
                "state": STATE,
                "well_apis": [well["api"] for well in row["wells"]],
                "remaining_wells": row["remaining_wells"],
                "coordinates": {"latitude": point[0], "longitude": point[1]} if point else None,
                "official_category": row["official_category"],
                "official_score": row["official_score"],
                "predicted_category": prediction[sid],
                "change_status": row["change_status"],
                "review_reasons": reasons,
            }
        self._by_id = sorted(self._summaries)  # Location ID string order
        self._queue = sorted((i for i in self._by_id if self._summaries[i]["review_reasons"]),
                             key=lambda i: (QUEUE_ORDER.get(self._summaries[i]["predicted_category"], 3), i))
        self._changed = [i for i in self._by_id if self._summaries[i]["change_status"] in ("changed", "new")]

    def _smoke_check(self):
        from predict import predict  # the saved CLI, on the same database and model

        self.reference_ids = reference_ids(self._summaries)
        for sid in self.reference_ids:
            try:
                cli = predict(self.database, self.model_dir, sid)
            except Exception as exc:  # noqa: BLE001 - any CLI failure fails the check
                raise ReleaseError(f"smoke check could not score {sid} with training/predict.py: {exc!r}")
            site = self._summaries[sid]
            cli_official = (cli["official_observed"] or {}).get("priority_rank")
            if (site["predicted_category"], site["official_category"]) != (cli["predicted_category"], cli_official):
                raise ReleaseError(f"smoke check failed for {sid}: served values differ from training/predict.py")

    @property
    def needs_review_count(self):
        return len(self._queue)

    # ------------------------------------------------------------ readiness
    def ready(self):
        """Cheap per-request check that the database is still present and readable."""
        try:
            with closing(connect(self.database)) as db:
                return db.execute("SELECT value FROM meta_pipeline_state WHERE key='ml'").fetchone()[0] == "complete"
        except (sqlite3.Error, TypeError):
            return False

    # ------------------------------------------------------------ read API
    def sites(self, params):
        q = params.get("q")
        review = params.get("review")
        limit = _bounded_int(params.get("limit"), DEFAULT_LIMIT, 1, MAX_LIMIT)
        offset = _bounded_int(params.get("offset"), 0, 0, MAX_OFFSET)
        if q is not None and q != "" and not LOCATION_ID.match(q):
            raise _invalid()
        if review not in (None, "needs_review", "changed"):
            raise _invalid()
        if q == "":
            return {"snapshot_id": self.snapshot_id, "items": [], "next_offset": None}
        ids = self._queue if review == "needs_review" else self._changed if review == "changed" else self._by_id
        if q:
            ids = [i for i in ids if i.startswith(q)]
        page = ids[offset:offset + limit]
        more = offset + limit < len(ids)
        return {"snapshot_id": self.snapshot_id, "items": [self._summaries[i] for i in page],
                "next_offset": offset + limit if more else None}

    def _site(self, location_id):
        if not LOCATION_ID.match(location_id or ""):
            raise _invalid()
        site = self._summaries.get(location_id)
        if site is None:
            raise RequestError(404, "site_not_found", f"Location ID {location_id} is outside this snapshot.")
        return site

    def prediction(self, location_id):
        site = self._site(location_id)
        try:
            with closing(connect(self.database)) as db:
                evidence = inspection_evidence(db, self._provenance[location_id])
                history = inspection_summary(db, location_id)
        except sqlite3.Error:
            raise RequestError(503, "service_unavailable", "The prediction service is temporarily unavailable.")
        return {"site": site, "snapshot_id": self.snapshot_id, "model_version": self.model_version,
                "predicted_category": site["predicted_category"], "official_category": site["official_category"],
                "evidence": evidence, "inspection_summary": history, "wells": self._wells[location_id],
                "changes": self._changes[location_id], "previous_snapshot_id": self.previous_snapshot_id}

    def inspections(self, location_id, params):
        """One page of the site's inspections, newest first, each with its findings."""
        self._site(location_id)
        limit = _bounded_int(params.get("limit"), DEFAULT_INSPECTION_LIMIT, 1, MAX_INSPECTION_LIMIT)
        offset = _bounded_int(params.get("offset"), 0, 0, MAX_OFFSET)
        try:
            with closing(connect(self.database)) as db:
                total = db.execute("SELECT COUNT(*) FROM harm_inspections WHERE location_id=?",
                                   (location_id,)).fetchone()[0]
                page = db.execute("SELECT inspection_id, doc_num, inspection_date FROM harm_inspections "
                                  "WHERE location_id=? ORDER BY inspection_date IS NULL, inspection_date DESC, "
                                  "doc_num DESC LIMIT ? OFFSET ?", (location_id, limit, offset)).fetchall()
                found, statuses = collections.defaultdict(list), collections.defaultdict(dict)
                ids = [r["inspection_id"] for r in page]
                if ids:
                    rows = db.execute(
                        f"SELECT c.* FROM harm_inspection_children c WHERE c.location_id=? "
                        f"AND c.inspection_id IN ({','.join('?' * len(ids))}) AND {FINDING_HAS_CONTENT} "
                        f"ORDER BY c.record_kind, c.raw_table, c.raw_row_number", (location_id, *ids))
                    for row in rows:
                        if row["record_kind"] == WELL_STATUS_KIND:
                            api, code = format_api(row["api10"]), clean_text(row["status_raw"])
                            if api and code:
                                statuses[row["inspection_id"]].setdefault(api, set()).add(code)
                        else:
                            found[row["inspection_id"]].append(finding(row))
        except sqlite3.Error:
            raise RequestError(503, "service_unavailable", "The prediction service is temporarily unavailable.")
        items = [{"document_number": clean_text(r["doc_num"]), "inspection_date": r["inspection_date"],
                  "well_statuses": [{"well_api": api, "status": only_value(codes)}
                                    for api, codes in sorted(statuses[r["inspection_id"]].items())],
                  "findings": found[r["inspection_id"]]} for r in page]
        return {"location_id": location_id, "snapshot_id": self.snapshot_id, "total": total, "items": items,
                "next_offset": offset + limit if offset + limit < total else None}

    def export(self):
        return {"snapshot_id": self.snapshot_id, "previous_snapshot_id": self.previous_snapshot_id,
                "model_version": self.model_version, "gis_as_of": self.gis_as_of,
                "inspections_as_of": self.inspections_as_of,
                "items": [self._summaries[i] for i in self._by_id]}


def _invalid():
    return RequestError(400, "invalid_request", "Enter a valid ECMC Location ID and paging parameters.")


def _bounded_int(value, default, low, high):
    if value is None:
        return default
    if not re.match(r"^[0-9]{1,6}$", value):
        raise _invalid()
    number = int(value)
    if not low <= number <= high:
        raise _invalid()
    return number
