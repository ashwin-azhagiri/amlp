"""Operator sign-in, uploads, import jobs and publication (API.md "Refresh and upload contract")."""
import base64
import json
import logging
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _folder in ("data_build", "training", "app/server"):
    sys.path.insert(0, str(ROOT / _folder))
import publication  # noqa: E402
import serve_api  # noqa: E402
import serving  # noqa: E402
import snapshot_builder  # noqa: E402

WAREHOUSE = ROOT / "data/amlp.sqlite"
MODEL_DIR = ROOT / "artifacts/latest_v1"
NOVEMBER = ROOT / "data/raw/colorado_ecmc/2026-11-08"
DECEMBER = ROOT / "data/raw/colorado_ecmc/2026-12-09"
NEEDS_DATA = unittest.skipUnless(WAREHOUSE.is_file() and (DECEMBER / "WELLS_SHP.ZIP").is_file(),
                                 "full database or the December GIS pair is missing")
PASSWORD = "correct horse battery"


def multipart(fields):
    boundary = uuid.uuid4().hex
    body = b""
    for name, (filename, data) in fields.items():
        disposition = f'form-data; name="{name}"' + (f'; filename="{filename}"' if filename else "")
        body += f"--{boundary}\r\nContent-Disposition: {disposition}\r\n\r\n".encode() + data + b"\r\n"
    return body + f"--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def pair_fields(folder, as_of):
    return {"owp_zip": ("OWP_SHP.ZIP", (folder / "OWP_SHP.ZIP").read_bytes()),
            "wells_zip": ("WELLS_SHP.ZIP", (folder / "WELLS_SHP.ZIP").read_bytes()),
            "gis_as_of": (None, as_of.encode())}


class Api:
    def __init__(self, tmp, **kwargs):
        self.tmp = tmp
        credentials = tmp / "operators.json"
        if not credentials.exists():
            serve_api.add_operator(credentials, "admin1", PASSWORD)
        options = {"operator_credentials": credentials, "store_dir": tmp / "store", **kwargs}
        self.server, _ = serve_api.make_server(WAREHOUSE, MODEL_DIR, port=0, **options)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def importer(self):
        return self.server.operators.importer

    def call(self, path, method="GET", body=None, headers=None):
        request = urllib.request.Request(self.base + path, data=body, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, json.loads(response.read() or b"null"), response.headers
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read() or b"null"), err.headers

    def login(self, user="admin1", password=PASSWORD):
        return self.call("/api/v1/admin/login", "POST", json.dumps({"username": user, "password": password}).encode(),
                         {"Content-Type": "application/json"})

    def token(self):
        status, body, _ = self.login()
        assert status == 200, body
        return {"Authorization": "Bearer " + body["token"]}

    def upload(self, auth, fields):
        body, content_type = multipart(fields)
        return self.call("/api/v1/admin/uploads", "POST", body, {**auth, "Content-Type": content_type})

    def run(self, auth, fields):
        status, body, headers = self.upload(auth, fields)
        assert status == 202, body
        assert headers["Location"] == f"/api/v1/admin/jobs/{body['job_id']}"
        self.importer.wait(body["job_id"])
        return self.call(headers["Location"], headers=auth)[1]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@NEEDS_DATA
class SnapshotBuilderTest(unittest.TestCase):
    def test_rebuilding_november_reproduces_the_served_baseline(self):
        self.assertEqual(snapshot_builder.check_baseline_parity(WAREHOUSE, NOVEMBER), 2263)
        built = snapshot_builder.build_snapshot(NOVEMBER, WAREHOUSE)["sites"]
        logging.disable(logging.CRITICAL)
        try:
            release = serving.Release(WAREHOUSE, MODEL_DIR)
        finally:
            logging.disable(logging.NOTSET)
        for item in release.export()["items"]:
            site = built[item["location_id"]]
            point = site["coordinates"]
            self.assertEqual(
                {"site_name": site["site_name"], "county": site["county"], "remaining_wells": site["remaining_wells"],
                 "official_category": site["official_category"], "official_score": site["official_score"],
                 "coordinates": {"latitude": point[0], "longitude": point[1]} if point else None,
                 "well_apis": [w["api"] for w in site["wells"]]},
                {k: item[k] for k in ("site_name", "county", "remaining_wells", "official_category",
                                      "official_score", "coordinates", "well_apis")}, item["location_id"])
            self.assertEqual(site["wells"], release.prediction(item["location_id"])["wells"])

    def test_december_builds_its_open_catalog(self):
        built = snapshot_builder.build_snapshot(DECEMBER, WAREHOUSE)
        self.assertEqual(len(built["sites"]), 2467)
        self.assertEqual(built["inspection_cutoff"], "2026-11-08")  # inspections carried forward
        self.assertEqual({s["kind"] for s in built["sources"]}, {"gis_owp", "gis_wells"})

    def test_missing_files_are_refused(self):
        with self.assertRaises(snapshot_builder.BuildError):
            snapshot_builder.build_snapshot(Path(tempfile.mkdtemp()), WAREHOUSE)


@NEEDS_DATA
class OperatorSignInTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.CRITICAL)
        cls.tmp = Path(tempfile.mkdtemp())
        serve_api.add_viewer(cls.tmp / "viewers.json", "viewer1", PASSWORD)
        cls.api = Api(cls.tmp, viewer_credentials=cls.tmp / "viewers.json")

    @classmethod
    def tearDownClass(cls):
        cls.api.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)
        logging.disable(logging.NOTSET)

    def viewer(self):
        return {"Authorization": "Basic " + base64.b64encode(f"viewer1:{PASSWORD}".encode()).decode()}

    def test_credentials_file_holds_only_salted_hashes(self):
        text = (self.tmp / "operators.json").read_text()
        self.assertNotIn("correct horse", text)
        self.assertIn('"operators"', text)
        self.assertEqual((self.tmp / "operators.json").stat().st_mode & 0o777, 0o600)

    def test_login_session_and_logout(self):
        status, body, _ = self.api.login()
        self.assertEqual((status, body["token_type"], body["username"]), (200, "Bearer", "admin1"))
        self.assertGreater(body["expires_at"], time.time())
        auth = {"Authorization": "Bearer " + body["token"]}
        self.assertEqual(self.api.call("/api/v1/admin/session", headers=auth)[1]["username"], "admin1")
        self.assertEqual(self.api.call("/api/v1/sites/export", headers=auth)[0], 200)  # operators can browse
        self.assertEqual(self.api.call("/api/v1/admin/logout", "POST", b"", auth)[0], 200)
        status, body, headers = self.api.call("/api/v1/admin/session", headers=auth)
        self.assertEqual((status, body["error"]["code"]), (401, "authentication_required"))
        self.assertIn("Bearer", headers["WWW-Authenticate"])  # no browser password pop-up

    def test_admin_routes_need_an_operator_token(self):
        routes = [("GET", "/api/v1/admin/session"), ("GET", "/api/v1/admin/jobs/job-0000000000000000"),
                  ("POST", "/api/v1/admin/uploads"), ("POST", "/api/v1/admin/restore"),
                  ("POST", "/api/v1/admin/refresh"), ("POST", "/api/v1/admin/logout")]
        for method, path in routes:
            body = b"" if method == "POST" else None
            status, error, _ = self.api.call(path, method, body)
            self.assertEqual((status, error["error"]["code"]), (401, "authentication_required"), path)
            status, error, _ = self.api.call(path, method, body, self.viewer())
            self.assertEqual((status, error["error"]["code"]), (403, "operator_required"), path)
            status, error, _ = self.api.call(path, method, body, {"Authorization": "Bearer not.a-token"})
            self.assertEqual(status, 401, path)
        self.assertEqual(self.api.call("/api/v1/sites/export")[0], 401)  # viewer sign-in still applies
        self.assertEqual(self.api.call("/api/v1/sites/export", headers=self.viewer())[0], 200)

    def test_tampered_and_expired_tokens_are_refused(self):
        token = self.api.login()[1]["token"]
        body, _, signature = token.partition(".")
        claims = json.loads(serve_api._unb64(body))
        forged = serve_api._b64(json.dumps({**claims, "sub": "someone"}).encode()) + "." + signature
        self.assertIsNone(self.api.server.operators.tokens.check("Bearer " + forged))
        expired = serve_api.Tokens(ttl=-5)
        self.assertIsNone(expired.check("Bearer " + expired.issue("admin1")[0]))
        other = serve_api.Tokens()  # a token signed by another server secret
        self.assertIsNone(self.api.server.operators.tokens.check("Bearer " + other.issue("admin1")[0]))

    def test_bad_login_requests(self):
        self.assertEqual(self.api.login(password="wrong password")[0], 401)
        self.assertEqual(self.api.login(user="nobody")[0], 401)
        status, body, _ = self.api.call("/api/v1/admin/login", "POST", b"not json", {"Content-Type": "application/json"})
        self.assertEqual((status, body["error"]["code"]), (400, "invalid_request"))
        self.api.server.operators.throttle.succeeded("127.0.0.1")

    def test_repeated_failures_are_throttled(self):
        throttle = self.api.server.operators.throttle
        try:
            for _ in range(serve_api.LOGIN_ATTEMPTS):
                self.assertEqual(self.api.login(password="wrong password")[0], 401)
            status, body, _ = self.api.login()  # even the right password waits
            self.assertEqual((status, body["error"]["code"]), (429, "too_many_attempts"))
        finally:
            throttle.succeeded("127.0.0.1")
        self.assertEqual(self.api.login()[0], 200)

    def test_fetching_from_ecmc_is_not_available_yet(self):
        status, body, _ = self.api.call("/api/v1/admin/refresh", "POST", b"", self.api.token())
        self.assertEqual((status, body["error"]["code"]), (503, "service_unavailable"))

    def test_cors_preflight_allows_operator_requests(self):
        api = Api(Path(tempfile.mkdtemp()), allowed_origins=["http://localhost:5173"])
        try:
            request = urllib.request.Request(api.base + "/api/v1/admin/uploads", method="OPTIONS",
                                             headers={"Origin": "http://localhost:5173"})
            with urllib.request.urlopen(request) as response:
                self.assertIn("POST", response.headers["Access-Control-Allow-Methods"])
                self.assertIn("Content-Type", response.headers["Access-Control-Allow-Headers"])
                self.assertIn("Location", response.headers["Access-Control-Expose-Headers"])
        finally:
            api.close()


@NEEDS_DATA
class UploadValidationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.CRITICAL)
        cls.tmp = Path(tempfile.mkdtemp())
        cls.api = Api(cls.tmp, max_upload_mb=40)
        cls.auth = cls.api.token()

    @classmethod
    def tearDownClass(cls):
        cls.api.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)
        logging.disable(logging.NOTSET)

    def assertRejected(self, fields, message_part, status=400):
        got, body, _ = self.api.upload(self.auth, fields)
        self.assertEqual(got, status, body)
        self.assertIn(message_part, body["error"]["message"])

    def test_form_problems_are_rejected_before_a_job_starts(self):
        fields = pair_fields(DECEMBER, "2026-12-09")
        self.assertRejected({k: v for k, v in fields.items() if k != "wells_zip"}, "Missing form fields: wells_zip")
        self.assertRejected({**fields, "inspections_zip": ("x.zip", b"x"), "inspections_as_of": (None, b"2026-12-01")},
                            "Inspection uploads are not supported yet")
        self.assertRejected({**fields, "notes": (None, b"hello")}, "Unknown form fields")
        self.assertRejected({**fields, "gis_as_of": (None, b"12/09/2026")}, "YYYY-MM-DD")
        self.assertRejected({**fields, "gis_as_of": (None, b"2999-01-01")}, "future")
        status, body, _ = self.api.call("/api/v1/admin/uploads", "POST", b"{}",
                                        {**self.auth, "Content-Type": "application/json"})
        self.assertEqual((status, body["error"]["code"]), (400, "invalid_request"))

    def test_oversized_upload_is_refused(self):
        small = Api(Path(tempfile.mkdtemp()), max_upload_mb=1)
        try:
            got, body, _ = small.upload(small.token(), pair_fields(DECEMBER, "2026-12-09"))
            self.assertEqual((got, body["error"]["code"]), (413, "upload_too_large"))
        finally:
            small.close()

    def test_bad_files_fail_the_job_and_keep_the_active_data(self):
        job = self.api.run(self.auth, {"owp_zip": ("OWP_SHP.ZIP", b"not a zip"),
                                       "wells_zip": ("WELLS_SHP.ZIP", b"not a zip either"),
                                       "gis_as_of": (None, b"2026-12-09")})
        self.assertEqual((job["status"], job["stage"], job["error"]["code"]), ("failed", "validating", "invalid_request"))
        self.assertIn("not a valid zip", job["error"]["message"])
        self.assertEqual(self.api.call("/api/v1/sites/export")[1]["snapshot_id"], "gis_2026_11_08")
        self.assertEqual(list((self.tmp / "store" / "uploads").iterdir()), [])  # uploads are cleaned up

    def test_baseline_files_are_a_duplicate(self):
        job = self.api.run(self.auth, pair_fields(NOVEMBER, "2026-12-09"))
        self.assertEqual((job["status"], job["snapshot_id"]), ("succeeded", "gis_2026_11_08"))
        self.assertEqual(job["counts"], {"added_sites": 0, "removed_sites": 0, "changed_sites": 0,
                                         "needs_review_sites": 0})

    def test_as_of_must_follow_the_active_data(self):
        job = self.api.run(self.auth, pair_fields(DECEMBER, "2026-11-01"))
        self.assertEqual(job["status"], "failed")
        self.assertIn("must be after", job["error"]["message"])

    def test_unknown_job(self):
        status, body, _ = self.api.call("/api/v1/admin/jobs/job-0000000000000000", headers=self.auth)
        self.assertEqual((status, body["error"]["code"]), (404, "job_not_found"))
        self.assertEqual(self.api.call("/api/v1/admin/jobs/../../etc", headers=self.auth)[0], 404)


@NEEDS_DATA
class PublicationTest(unittest.TestCase):
    """One store through a full cycle: import December, re-import, restore, re-publish, restart."""

    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        logging.disable(logging.NOTSET)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_import_publishes_rescored_snapshot_and_survives_restart(self):
        api = Api(self.tmp)
        try:
            auth = api.token()
            before = api.call("/api/v1/sites/export")[1]
            first, accepted, _ = api.upload(auth, pair_fields(DECEMBER, "2026-12-09"))
            self.assertEqual((first, accepted["status"]), (202, "queued"))
            second, busy, _ = api.upload(auth, pair_fields(DECEMBER, "2026-12-09"))  # one import at a time
            self.assertEqual((second, busy["error"]["code"]), (409, "import_in_progress"))
            self.assertEqual(api.call("/api/v1/sites/export")[1]["snapshot_id"], "gis_2026_11_08")  # still browsing
            job = api.importer.wait(accepted["job_id"])
            self.assertEqual((job["status"], job["snapshot_id"], job["error"]), ("succeeded", "gis_2026_12_09", None))
            self.assertEqual(job["counts"], {"added_sites": 207, "removed_sites": 3, "changed_sites": 27,
                                             "needs_review_sites": 247})

            export = api.call("/api/v1/sites/export")[1]
            self.assertEqual((export["snapshot_id"], export["previous_snapshot_id"], export["gis_as_of"],
                              export["model_version"]), ("gis_2026_12_09", "gis_2026_11_08", "2026-12-09",
                                                         before["model_version"]))
            items = {i["location_id"]: i for i in export["items"]}
            self.assertEqual(len(items), 2467)
            statuses = [i["change_status"] for i in items.values()]
            self.assertEqual((statuses.count("new"), statuses.count("changed")), (207, 27))
            new = next(i for i in items.values() if i["change_status"] == "new")
            self.assertIn("new_site", new["review_reasons"])
            self.assertTrue(new["predicted_category"])  # new sites are scored by the same model
            changed = next(i for i in items.values() if i["change_status"] == "changed")
            detail = api.call(f"/api/v1/sites/{changed['location_id']}/prediction")[1]
            self.assertTrue(detail["changes"])
            self.assertEqual(detail["previous_snapshot_id"], "gis_2026_11_08")
            self.assertIn("data_changed", detail["site"]["review_reasons"])
            queue = api.call("/api/v1/sites?review=needs_review&limit=100&offset=0")[1]
            self.assertEqual(len(queue["items"]), 100)
            changed_page = api.call("/api/v1/sites?review=changed&limit=100&offset=200")[1]
            self.assertEqual(len(changed_page["items"]), 34)  # 207 new + 27 changed
            removed = {i["location_id"] for i in before["items"]} - set(items)
            self.assertEqual(len(removed), 3)
            self.assertEqual(api.call(f"/api/v1/sites/{removed.pop()}/prediction")[0], 404)
            unchanged = [sid for sid, i in items.items() if i["change_status"] == "unchanged"]
            old = {i["location_id"]: i for i in before["items"]}
            same = sum(items[s]["predicted_category"] == old[s]["predicted_category"] for s in unchanged)
            self.assertEqual(same, len(unchanged))  # no source change, no prediction change

            again = api.run(auth, pair_fields(DECEMBER, "2026-12-09"))  # duplicate of the active data
            self.assertEqual((again["status"], again["snapshot_id"], again["counts"]["changed_sites"]),
                             ("succeeded", "gis_2026_12_09", 0))
            status, accepted, _ = api.call("/api/v1/admin/restore", "POST", b"", auth)
            self.assertEqual(status, 202)
            restore = api.importer.wait(accepted["job_id"])
            self.assertEqual((restore["status"], restore["snapshot_id"]), ("succeeded", "gis_2026_11_08"))
            self.assertEqual(api.call("/api/v1/sites/export")[1], before)
            republished = api.run(auth, pair_fields(DECEMBER, "2026-12-09"))  # back to December, no rebuild
            self.assertEqual((republished["status"], republished["snapshot_id"]), ("succeeded", "gis_2026_12_09"))
        finally:
            api.close()

        restarted = Api(self.tmp)  # restart keeps the active snapshot and the job history
        try:
            self.assertEqual(restarted.call("/api/v1/sites/export")[1]["snapshot_id"], "gis_2026_12_09")
            auth = restarted.token()
            self.assertEqual(restarted.call(f"/api/v1/admin/jobs/{job['job_id']}", headers=auth)[1], job)
        finally:
            restarted.close()

    def test_interrupted_jobs_are_failed_on_restart(self):
        store = publication.Store(self.tmp / "store", NOVEMBER)
        store.save_job({"job_id": "job-00000000000000aa", "kind": "upload", "status": "running",
                        "stage": "scoring", "snapshot_id": None, "counts": None, "error": None})
        api = Api(self.tmp)
        try:
            job = api.call("/api/v1/admin/jobs/job-00000000000000aa", headers=api.token())[1]
            self.assertEqual((job["status"], job["error"]["code"]), ("failed", "internal_error"))
        finally:
            api.close()

    def test_corrupted_published_snapshot_falls_back_to_the_baseline(self):
        store = publication.Store(self.tmp / "store", NOVEMBER)
        (store.root / "snapshots" / "gis_2026_12_09.json").write_text("{}")
        store.set_active({"snapshot_id": "gis_2026_12_09", "kind": "published", "gis_as_of": "2026-12-09",
                          "sha256": "0" * 64})
        api = Api(self.tmp)
        try:
            self.assertEqual(api.call("/api/v1/sites/export")[1]["snapshot_id"], "gis_2026_11_08")
        finally:
            api.close()


if __name__ == "__main__":
    unittest.main()
