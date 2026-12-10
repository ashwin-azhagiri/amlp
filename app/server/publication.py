"""Operator imports: validate an uploaded GIS pair, rebuild and re-score, and publish atomically.

Used by serve_api.py for the operator routes (API.md "Refresh and upload
contract"). The model stays fixed: an import rebuilds the model inputs for the
new pair (snapshot_builder.py) and scores them with the saved classifier. Nothing
retrains.

Store layout (default data/serving/, kept out of Git):

    active.json                    {"snapshot_id", "kind": "baseline"|"published", "sha256", ...}
    snapshots/<snapshot_id>.json   a published snapshot: sites, model inputs, changes, sources
    pairs/<snapshot_id>/           the GIS pair it was built from (base for the next comparison)
    jobs/<job_id>.json             job records, kept across restarts
    uploads/<job_id>/              files of a running job; removed when it finishes

One worker runs jobs one at a time, so the active snapshot cannot change under a
running import. A job publishes only after every step passes: the pair is valid, the
baseline still rebuilds exactly, the new snapshot loads and scores, and its file is
written. Publishing, restoring the baseline and serving after a restart only move
the active pointer. A failed, duplicate or repeated import leaves the active snapshot
unchanged.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
import queue
import re
import secrets
import shutil
import sys
import tempfile
import threading
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_gis_snapshots as cgs  # noqa: E402
import snapshot_builder  # noqa: E402
from serving import SNAPSHOT, GIS_AS_OF, Release, ReleaseError, RequestError, model_contract  # noqa: E402

log = logging.getLogger("amlp.publication")
SCHEMA_VERSION = "1"
JOB_ID = re.compile(r"^job-[0-9a-f]{16}$")
SNAPSHOT_ID = re.compile(r"^gis_[0-9]{4}_[0-9]{2}_[0-9]{2}$")
UPLOAD_FILES = {"owp_zip": cgs.FILES["owp"], "wells_zip": cgs.FILES["wells"]}

IMPORT_IN_PROGRESS = RequestError(409, "import_in_progress", "Another import is already running.")
JOB_NOT_FOUND = RequestError(404, "job_not_found", "This import job could not be found.")


class ImportFailed(Exception):
    """A safe, user-facing reason a job failed; the active snapshot is unchanged."""


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _write_json(path, payload):
    """Write JSON next to its target and move it into place in one step."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(payload, stream, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


class Store:
    def __init__(self, root, baseline_pair):
        self.root, self.baseline_pair = Path(root), Path(baseline_pair)
        for name in ("snapshots", "pairs", "jobs", "uploads"):
            (self.root / name).mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------ active pointer
    def active(self):
        try:
            record = json.loads((self.root / "active.json").read_text())
        except (OSError, ValueError):
            return self.baseline_record()
        return record if isinstance(record, dict) and record.get("snapshot_id") else self.baseline_record()

    def baseline_record(self):
        return {"snapshot_id": SNAPSHOT, "kind": "baseline", "gis_as_of": GIS_AS_OF, "sha256": None}

    def set_active(self, record):
        _write_json(self.root / "active.json", {**record, "activated_at": _now()})

    def pair_folder(self, record):
        return self.baseline_pair if record["kind"] == "baseline" else self.root / "pairs" / record["snapshot_id"]

    # ------------------------------------------------------------ snapshots
    def snapshot_path(self, snapshot_id):
        if not SNAPSHOT_ID.match(snapshot_id or ""):
            raise ImportFailed("invalid snapshot ID")
        return self.root / "snapshots" / f"{snapshot_id}.json"

    def save_snapshot(self, payload):
        data = json.dumps(payload, separators=(",", ":")).encode()
        path = self.snapshot_path(payload["snapshot_id"])
        if path.exists():
            raise ImportFailed(f"snapshot {payload['snapshot_id']} is already published")
        fd, temp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, path)
        except BaseException:
            Path(temp).unlink(missing_ok=True)
            raise
        return hashlib.sha256(data).hexdigest()

    def load_snapshot(self, record):
        data = self.snapshot_path(record["snapshot_id"]).read_bytes()
        if record.get("sha256") and hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ReleaseError(f"snapshot {record['snapshot_id']} does not match its recorded checksum")
        return json.loads(data)

    def published_record(self, snapshot_id):
        """The pointer record for an already published snapshot, or None."""
        path = self.snapshot_path(snapshot_id)
        if not path.is_file():
            return None
        data = path.read_bytes()
        payload = json.loads(data)
        return {"snapshot_id": snapshot_id, "kind": "published", "gis_as_of": payload["gis_as_of"],
                "sha256": hashlib.sha256(data).hexdigest(), "sources": payload["sources"]}

    # ------------------------------------------------------------ jobs
    def save_job(self, job):
        _write_json(self.root / "jobs" / f"{job['job_id']}.json", job)

    def load_job(self, job_id):
        if not JOB_ID.match(job_id or ""):
            return None
        try:
            return json.loads((self.root / "jobs" / f"{job_id}.json").read_text())
        except (OSError, ValueError):
            return None

    def interrupted_jobs(self):
        for path in (self.root / "jobs").glob("job-*.json"):
            try:
                job = json.loads(path.read_text())
            except (OSError, ValueError):
                continue
            if job.get("status") in ("queued", "running"):
                yield job


class ActiveRelease:
    """The release the read API serves; swapped in one step after a publication."""

    def __init__(self, release=None):
        self.release = release


def load_active_release(store, database, model_dir):
    """The release the active pointer names, or the baseline when it cannot be served."""
    record = store.active()
    if record["kind"] == "published":
        try:
            return Release(database, model_dir, snapshot=store.load_snapshot(record))
        except (OSError, ValueError, ReleaseError) as exc:
            log.error("active snapshot %s cannot be served (%s); serving the baseline", record["snapshot_id"], exc)
    return Release(database, model_dir)


def change_rows(comparison):
    """location_id -> (change_status, [SiteChange]) from compare_gis_snapshots.compare_catalogs."""
    status, changes = {}, {}
    for row in comparison["changes"]:
        sid = row["location_id"]
        if row["change_type"] == "added":
            status[sid] = "new"
        elif row["change_type"] == "changed":
            status.setdefault(sid, "changed")
            changes.setdefault(sid, []).append({"field": row["field"], "before": row["before"],
                                                "after": row["after"]})
    return status, changes


class Importer:
    def __init__(self, store, active, database, model_dir):
        self.store, self.active = store, active
        self.database, self.model_dir = Path(database), Path(model_dir)
        self._queue, self._lock, self._busy = queue.Queue(), threading.Lock(), None
        for job in store.interrupted_jobs():
            self._finish(job, error=("internal_error", "The server restarted before this import finished. "
                                                       "Start it again."))
        self._worker = threading.Thread(target=self._run, name="amlp-import", daemon=True)
        self._worker.start()

    # ------------------------------------------------------------ public
    def submit_upload(self, files, gis_as_of, user):
        """files: {"owp_zip": bytes, "wells_zip": bytes}. Returns the queued job."""
        try:
            as_of = dt.date.fromisoformat(gis_as_of)
        except (TypeError, ValueError):
            raise RequestError(400, "invalid_request", "Enter gis_as_of as a YYYY-MM-DD date.")
        if as_of > dt.date.today():
            raise RequestError(400, "invalid_request", "gis_as_of cannot be in the future.")
        return self._submit("upload", user, {"gis_as_of": as_of.isoformat()}, files)

    def submit_restore(self, user):
        return self._submit("restore", user, {}, None)

    def job(self, job_id):
        job = self.store.load_job(job_id)
        if job is None:
            raise JOB_NOT_FOUND
        return {k: job[k] for k in ("job_id", "status", "stage", "snapshot_id", "counts", "error")}

    def wait(self, job_id, timeout=120):
        """Block until the job finishes (tests and command-line use)."""
        deadline = dt.datetime.now() + dt.timedelta(seconds=timeout)
        while dt.datetime.now() < deadline:
            job = self.job(job_id)
            if job["status"] in ("succeeded", "failed"):
                return job
            threading.Event().wait(0.1)
        raise TimeoutError(job_id)

    # ------------------------------------------------------------ internals
    def _submit(self, kind, user, options, files):
        with self._lock:
            if self._busy is not None:
                raise IMPORT_IN_PROGRESS
            job_id = f"job-{secrets.token_hex(8)}"
            job = {"job_id": job_id, "kind": kind, "status": "queued", "stage": None, "snapshot_id": None,
                   "counts": None, "error": None, "user": user, "options": options, "created_at": _now()}
            if files is not None:
                folder = self.store.root / "uploads" / job_id
                folder.mkdir(parents=True)
                for field, name in UPLOAD_FILES.items():
                    (folder / name).write_bytes(files[field])
            self.store.save_job(job)
            self._busy = job_id
        self._queue.put(job_id)
        return job

    def _update(self, job, **fields):
        job.update(fields)
        self.store.save_job(job)

    def _finish(self, job, error=None, **fields):
        status = "failed" if error else "succeeded"
        self._update(job, status=status, error={"code": error[0], "message": error[1]} if error else None,
                     finished_at=_now(), **fields)
        shutil.rmtree(self.store.root / "uploads" / job["job_id"], ignore_errors=True)

    def _run(self):
        while True:
            job_id = self._queue.get()
            job = self.store.load_job(job_id)
            try:
                self._update(job, status="running", started_at=_now())
                if job["kind"] == "restore":
                    self._restore(job)
                else:
                    self._import(job)
            except ImportFailed as exc:
                self._finish(job, error=("invalid_request", str(exc)), stage=job.get("stage"))
            except Exception:  # noqa: BLE001 - report a safe error, log the details
                log.error("import %s failed:\n%s", job_id, traceback.format_exc())
                self._finish(job, error=("internal_error", "The import could not be completed. "
                                                           "The active data is unchanged."), stage=job.get("stage"))
            finally:
                with self._lock:
                    self._busy = None

    def _restore(self, job):
        self._update(job, stage="publishing")
        release = Release(self.database, self.model_dir)
        self.store.set_active(self.store.baseline_record())
        self.active.release = release
        log.info("job %s restored the baseline %s", job["job_id"], release.snapshot_id)
        self._finish(job, snapshot_id=release.snapshot_id, counts=None)

    def _import(self, job):
        folder = self.store.root / "uploads" / job["job_id"]
        gis_as_of = job["options"]["gis_as_of"]
        snapshot_id = "gis_" + gis_as_of.replace("-", "_")
        base = self.store.active()

        self._update(job, stage="validating")
        try:
            fresh_info = cgs.check_pair(folder)
        except cgs.ImportRejected as exc:
            raise ImportFailed(str(exc))
        hashes = {fresh_info[k]["sha256"] for k in cgs.FILES}
        base_hashes = {cgs.sha256(self.store.pair_folder(base) / name) for name in cgs.FILES.values()}
        if hashes == base_hashes:  # the active data already came from these files
            return self._finish(job, snapshot_id=base["snapshot_id"], counts=self._zero_counts())
        existing = self.store.published_record(snapshot_id)
        if existing is not None:
            if {s["sha256"] for s in existing["sources"]} != hashes:
                raise ImportFailed(f"A different import is already published as {snapshot_id}. "
                                   "Check gis_as_of.")
            return self._republish(job, existing)  # e.g. after restoring the baseline
        if gis_as_of <= base["gis_as_of"]:
            raise ImportFailed(f"gis_as_of must be after the active data's date ({base['gis_as_of']}).")
        try:
            base_sites, _, _ = cgs.load_pair(self.store.pair_folder(base))
            fresh_sites, _, problems = cgs.load_pair(folder)
        except (ValueError, KeyError, UnicodeDecodeError) as exc:
            raise ImportFailed(f"The GIS files could not be read: {exc}")
        blocking = [p for p in problems if p["blocking"]]
        if blocking:
            shown = "; ".join(f"{p['location_id']}: {p['issue']}" for p in blocking[:5])
            raise ImportFailed(f"{len(blocking)} blocking data problems ({shown})")
        comparison = cgs.compare_catalogs(base_sites, fresh_sites)

        self._update(job, stage="building_features")
        try:
            snapshot_builder.check_baseline_parity(self.database, self.store.baseline_pair)
            built = snapshot_builder.build_snapshot(folder, self.database)
        except snapshot_builder.BuildError as exc:
            raise ImportFailed(f"The model inputs could not be built: {exc}")
        open_ids = {k for k, s in fresh_sites.items() if s["in_open_catalog"]}
        if set(built["sites"]) != open_ids:
            raise ImportFailed("The rebuilt catalog does not match the validated open catalog.")
        status, changes = change_rows(comparison)
        for sid, site in built["sites"].items():
            site["change_status"] = status.get(sid, "unchanged")
            site["changes"] = changes.get(sid, [])
        model_version, feature_schema = model_contract(self.model_dir)
        payload = {
            "schema_version": SCHEMA_VERSION, "snapshot_id": snapshot_id,
            "previous_snapshot_id": base["snapshot_id"], "model_version": model_version,
            "feature_schema": feature_schema, "gis_as_of": gis_as_of, "inspections_as_of": None,
            "inspection_cutoff": built["inspection_cutoff"], "sources": built["sources"],
            "created_at": _now(), "job_id": job["job_id"], "created_by": job["user"],
            "sites": built["sites"],
        }

        self._update(job, stage="scoring")
        try:
            release = Release(self.database, self.model_dir, snapshot=payload)
        except ReleaseError as exc:
            raise ImportFailed(f"The new snapshot failed its serving checks: {exc}")
        counts = {"added_sites": len(comparison["added"]), "removed_sites": len(comparison["removed"]),
                  "changed_sites": sum(s == "changed" for s in status.values()),
                  "needs_review_sites": release.needs_review_count}

        self._update(job, stage="publishing")
        pair = self.store.root / "pairs" / snapshot_id
        shutil.rmtree(pair, ignore_errors=True)
        shutil.copytree(folder, pair)
        digest = self.store.save_snapshot(payload)
        self.store.set_active({"snapshot_id": snapshot_id, "kind": "published", "gis_as_of": gis_as_of,
                               "sha256": digest, "previous_snapshot_id": base["snapshot_id"]})
        self.active.release = release
        log.info("job %s published %s: %s", job["job_id"], snapshot_id, counts)
        self._finish(job, snapshot_id=snapshot_id, counts=counts)

    def _republish(self, job, record):
        self._update(job, stage="publishing")
        release = Release(self.database, self.model_dir, snapshot=self.store.load_snapshot(record))
        self.store.set_active({k: record[k] for k in ("snapshot_id", "kind", "gis_as_of", "sha256")})
        self.active.release = release
        self._finish(job, snapshot_id=record["snapshot_id"],
                     counts={"added_sites": 0, "removed_sites": 0, "changed_sites": 0,
                             "needs_review_sites": release.needs_review_count})

    @staticmethod
    def _zero_counts():
        return {"added_sites": 0, "removed_sites": 0, "changed_sites": 0, "needs_review_sites": 0}
