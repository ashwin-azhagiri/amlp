"""Load a serving release and answer the read API (API.md) without any HTTP code.

A release (see build_serving_release.py, prepopulated from the full research
warehouse) is a folder with release.json and serving.sqlite; serving.sqlite holds
both the site catalog and the feature rows, so no other database is needed at
runtime. Loading verifies every file checksum, the model bundle against its
results.json, the ordered feature contract, the dataset version and one-to-one
coverage of catalog and feature rows, then repeats the release's reference
predictions (recorded from scripts/predict.py when the release was built) as a
smoke check. Any failure raises ReleaseError and the server falls back to the
previous release or reports itself unavailable; the reason is logged, never sent
to clients.

Predictions come from the saved classifier (the preferred category path in
results.json), computed once at load for every catalog site, exactly as
scripts/predict.py computes them for one site.
"""

from __future__ import annotations

import hashlib
import json
import pickle
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from train_ml import FEATURES, matrix  # noqa: E402

LOCATION_ID = re.compile(r"^[0-9]{1,12}$")
CATEGORIES = ("Low", "Medium", "High")
QUEUE_ORDER = {"High": 0, "Medium": 1, "Low": 2}
DEFAULT_LIMIT, MAX_LIMIT, MAX_OFFSET = 25, 100, 100000


class ReleaseError(Exception):
    """The release cannot be served."""


class RequestError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _checked(root, entry, name):
    path = (Path(root) / entry["path"]).resolve()
    if not path.is_file():
        raise ReleaseError(f"{name} missing: {path}")
    if _sha256(path) != entry["sha256"]:
        raise ReleaseError(f"{name} checksum mismatch: {path}")
    return path


class Release:
    """An immutable, fully validated serving snapshot held in memory."""

    def __init__(self, release_dir, root):
        release_dir, root = Path(release_dir), Path(root)
        try:
            meta = json.loads((release_dir / "release.json").read_text())
            files = meta["files"]
            self.snapshot_id = meta["snapshot_id"]
            self.previous_snapshot_id = meta["previous_snapshot_id"]
            self.model_version = meta["model_version"]
            self.gis_as_of = meta["gis_as_of"]
            self.inspections_as_of = meta["inspections_as_of"]
            dataset = meta["dataset_version"]
            if meta.get("release_schema") != "2":
                raise ValueError(f"unsupported release_schema {meta.get('release_schema')!r}")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ReleaseError(f"unreadable release.json: {exc!r}")
        serving_db = _checked(root, files["serving_database"], "serving database")
        bundle_path = _checked(root, files["model_bundle"], "model bundle")
        results = json.loads(_checked(root, files["model_results"], "model results").read_text())
        if results.get("artifact_sha256") != files["model_bundle"]["sha256"]:
            raise ReleaseError("model bundle does not match its results.json")
        if results.get("preferred_category_path") != "classifier":
            raise ReleaseError("unsupported preferred category path")
        # Only the trusted bundle named and hashed by the release is unpickled.
        bundle = pickle.loads(bundle_path.read_bytes())
        if bundle.get("features") != FEATURES:
            raise ReleaseError("model feature contract does not match train_ml.FEATURES")
        if bundle.get("dataset_version") != dataset:
            raise ReleaseError("model dataset version does not match the release")

        try:
            with closing(sqlite3.connect(f"file:{serving_db}?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                sites = [dict(r) for r in db.execute("SELECT * FROM serving_sites")]
                features = db.execute("SELECT * FROM ml_features WHERE dataset_version=? ORDER BY location_id",
                                      (dataset,)).fetchall()
        except sqlite3.Error as exc:
            raise ReleaseError(f"serving database unreadable: {exc}")
        ids = [s["location_id"] for s in sites]
        if len(ids) != len(set(ids)) or not all(LOCATION_ID.match(i or "") for i in ids):
            raise ReleaseError("catalog Location IDs are missing, invalid or duplicated")
        if set(ids) != {r["location_id"] for r in features} or len(features) != len(ids):
            raise ReleaseError("catalog and feature rows do not cover the same sites")
        if any(s["official_category"] not in (None, *CATEGORIES) for s in sites):
            raise ReleaseError("unknown official category in catalog")

        predicted = bundle["classifier"].predict(matrix(features)) if features else []
        prediction = {r["location_id"]: str(p) for r, p in zip(features, predicted)}
        if any(p not in CATEGORIES for p in prediction.values()):
            raise ReleaseError("classifier returned an unknown category")
        official = {s["location_id"]: s["official_category"] for s in sites}
        references = meta.get("reference_predictions") or []
        if not references:
            raise ReleaseError("release has no reference predictions for the smoke check")
        for ref in references:
            sid = ref.get("location_id")
            if (prediction.get(sid), official.get(sid)) != (ref.get("predicted_category"), ref.get("official_category")):
                raise ReleaseError(f"smoke check failed for {sid}: served predictions differ from the saved CLI")
        self.reference_count = len(references)

        self._summaries, self._evidence = {}, {}
        for s in sites:
            sid = s["location_id"]
            has_point = s["latitude"] is not None and s["longitude"] is not None
            self._summaries[sid] = {
                "location_id": sid,
                "remaining_wells": s["remaining_wells"],
                "coordinates": {"latitude": s["latitude"], "longitude": s["longitude"]} if has_point else None,
                "official_category": s["official_category"],
                "predicted_category": prediction.get(sid),
                # The baseline has no earlier published inventory to compare with.
                "change_status": "no_comparison",
                "review_reasons": [] if s["official_category"] else ["no_official_priority"],
            }
            self._evidence[sid] = {"last_inspection_date": s["last_inspection_date"],
                                   "inspection_count_3y": s["recent_inspection_count"],
                                   "source_url": s["source_url"]}
        self._by_id = sorted(self._summaries)  # Location ID string order
        self._queue = sorted((i for i in self._by_id if self._summaries[i]["review_reasons"]),
                             key=lambda i: (QUEUE_ORDER.get(self._summaries[i]["predicted_category"], 3), i))
        self._changed = [i for i in self._by_id if self._summaries[i]["change_status"] == "changed"]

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
        return {"site": site, "snapshot_id": self.snapshot_id, "model_version": self.model_version,
                "predicted_category": site["predicted_category"], "official_category": site["official_category"],
                "evidence": self._evidence[location_id], "changes": [],
                "previous_snapshot_id": self.previous_snapshot_id}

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
