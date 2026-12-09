"""Answer the read API (API.md) from the full application database, without HTTP code.

The backend reads data/amlp.sqlite (docs/DATA_LAYERS.md, built with the onboarding
commands) read-only, following API.md "Application database":

    catalog and official priority                 research_current_open_sites (gis_2026_11_08)
    remaining wells                                the validated count in ml_features (the source
                                                   count with invalid values, e.g. more remaining
                                                   than total wells, kept as null)
    map coordinates                                raw_ecmc_owp, source owp_2026, one distinct
                                                   valid point per Location ID or null
    inspection evidence                            harm_inspections rows named in the site's
                                                   latest_v1 feature provenance, with the
                                                   feature cutoff and 3-year window
    model inputs                                   ml_features, dataset_version latest_v1

Loading checks the pipeline state, the frozen dataset and its snapshot, the saved
model's checksum and feature contract, and that catalog, labels and feature rows
agree. It scores every catalog site once with the saved classifier and repeats a few
sites with scripts/predict.py on the same database as a parity smoke check. Any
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


def reference_ids(summaries):
    ids = [i for i in REFERENCE_SITES if i in summaries]
    for category in ("High", "Medium", "Low"):
        ids += [i for i in sorted(summaries) if summaries[i]["official_category"] == category
                and i not in ids][:REFERENCES_PER_CATEGORY]
    return ids


class Release:
    """The validated November catalog and saved model, served from the full database."""

    def __init__(self, database, model_dir):
        self.database, self.model_dir = Path(database).resolve(), Path(model_dir).resolve()
        self.snapshot_id, self.previous_snapshot_id = SNAPSHOT, None
        self.model_version, self.gis_as_of, self.inspections_as_of = MODEL_VERSION, GIS_AS_OF, None
        bundle = load_model(self.model_dir)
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
        except sqlite3.Error as exc:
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

        predicted = bundle["classifier"].predict(matrix(features))
        prediction = {r["location_id"]: str(p) for r, p in zip(features, predicted)}
        if any(p not in CATEGORIES for p in prediction.values()):
            raise ReleaseError("classifier returned an unknown category")
        self._provenance = {r["location_id"]: r["provenance_json"] for r in features}
        valid_wells = {r["location_id"]: r["remaining_wells"] for r in features}

        self._summaries = {}
        for r in catalog:
            sid, pts = r["location_id"], points.get(r["location_id"], set())
            point = next(iter(pts)) if len(pts) == 1 else None
            wells = valid_wells[sid]
            self._summaries[sid] = {
                "location_id": sid,
                "remaining_wells": None if wells is None else int(wells),
                "coordinates": {"latitude": point[0], "longitude": point[1]} if point else None,
                "official_category": official[sid],
                "predicted_category": prediction.get(sid),
                # The November baseline has no earlier published inventory to compare with.
                "change_status": "no_comparison",
                "review_reasons": [] if official[sid] else ["no_official_priority"],
            }
        self._smoke_check()
        self._by_id = sorted(self._summaries)  # Location ID string order
        self._queue = sorted((i for i in self._by_id if self._summaries[i]["review_reasons"]),
                             key=lambda i: (QUEUE_ORDER.get(self._summaries[i]["predicted_category"], 3), i))
        self._changed = [i for i in self._by_id if self._summaries[i]["change_status"] == "changed"]

    def _smoke_check(self):
        from predict import predict  # the saved CLI, on the same database and model

        self.reference_ids = reference_ids(self._summaries)
        for sid in self.reference_ids:
            try:
                cli = predict(self.database, self.model_dir, sid)
            except Exception as exc:  # noqa: BLE001 - any CLI failure fails the check
                raise ReleaseError(f"smoke check could not score {sid} with scripts/predict.py: {exc!r}")
            site = self._summaries[sid]
            cli_official = (cli["official_observed"] or {}).get("priority_rank")
            if (site["predicted_category"], site["official_category"]) != (cli["predicted_category"], cli_official):
                raise ReleaseError(f"smoke check failed for {sid}: served values differ from scripts/predict.py")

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

    def prediction(self, location_id):
        if not LOCATION_ID.match(location_id or ""):
            raise _invalid()
        site = self._summaries.get(location_id)
        if site is None:
            raise RequestError(404, "site_not_found", f"Location ID {location_id} is outside this snapshot.")
        try:
            with closing(connect(self.database)) as db:
                evidence = inspection_evidence(db, self._provenance[location_id])
        except sqlite3.Error:
            raise RequestError(503, "service_unavailable", "The prediction service is temporarily unavailable.")
        return {"site": site, "snapshot_id": self.snapshot_id, "model_version": self.model_version,
                "predicted_category": site["predicted_category"], "official_category": site["official_category"],
                "evidence": evidence, "changes": [], "previous_snapshot_id": self.previous_snapshot_id}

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
