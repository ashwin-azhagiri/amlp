"""Backend acceptance checks from API.md, run over real HTTP against the November release."""
import json
import logging
import random
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_serving_release  # noqa: E402
import serve_api  # noqa: E402
from predict import predict  # noqa: E402

RELEASE = ROOT / "artifacts/serving/gis_2026_11_08"
# The full research warehouse (docs/DATA_LAYERS.md). It is generated, not tracked;
# checks that need it are skipped until it has been rebuilt.
WAREHOUSE = ROOT / "data/amlp.sqlite"
NEEDS_WAREHOUSE = unittest.skipUnless(WAREHOUSE.is_file(), "full warehouse data/amlp.sqlite not built")
OPENAPI = json.loads((ROOT / "docs/openapi.json").read_text())
ORIGIN = "http://localhost:5173"


def example(path, name=None):
    content = OPENAPI["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]
    return content["examples"][name]["value"] if name else content["example"]


class Server:
    def __init__(self, release_dir, **kwargs):
        self.server, self.release = serve_api.make_server(release_dir, port=0, allowed_origins=[ORIGIN], **kwargs)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def get(self, path, method="GET", headers=None):
        request = urllib.request.Request(self.base + path, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(request) as response:
                body = response.read()
                return response.status, json.loads(body) if body else None, response.headers
        except urllib.error.HTTPError as err:
            body = err.read()
            return err.code, json.loads(body) if body else None, err.headers

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class ReadApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.CRITICAL)
        cls.api = Server(RELEASE)

    @classmethod
    def tearDownClass(cls):
        cls.api.close()
        logging.disable(logging.NOTSET)

    def assertError(self, path, status, code):
        got, body, _ = self.api.get(path)
        self.assertEqual(got, status, path)
        self.assertEqual(set(body), {"error"})
        self.assertEqual(body["error"]["code"], code)
        self.assertTrue(body["error"]["message"])
        self.assertNotIn("/", body["error"]["message"].replace("Enter a valid", ""))  # no file paths

    def test_readiness(self):
        self.assertEqual(self.api.get("/healthz")[:2], (200, {"status": "ok"}))

    def test_prediction_examples_match_openapi_exactly(self):
        for location_id, name in (("159818", "ranked"), ("312749", "unranked")):
            status, body, _ = self.api.get(f"/api/v1/sites/{location_id}/prediction")
            self.assertEqual(status, 200)
            self.assertEqual(body, example("/api/v1/sites/{location_id}/prediction", name))

    @NEEDS_WAREHOUSE
    def test_predictions_match_the_saved_cli(self):
        with sqlite3.connect(RELEASE / "serving.sqlite") as db:
            ids = [r[0] for r in db.execute("SELECT location_id FROM serving_sites")]
        db.close()
        sample = ["159818", "312749"] + random.Random(7).sample(ids, 20)
        for location_id in sample:
            cli = predict(WAREHOUSE, ROOT / "artifacts/latest_v1", location_id)
            _, body, _ = self.api.get(f"/api/v1/sites/{location_id}/prediction")
            self.assertEqual(body["predicted_category"], cli["predicted_category"], location_id)
            official = (cli["official_observed"] or {}).get("priority_rank")
            self.assertEqual(body["official_category"], official, location_id)

    def test_catalog_example_and_prefix_search(self):
        status, body, _ = self.api.get("/api/v1/sites?q=159818")
        self.assertEqual((status, body), (200, example("/api/v1/sites")))
        _, body, _ = self.api.get("/api/v1/sites?q=1598&limit=100")
        self.assertTrue(body["items"])
        self.assertTrue(all(i["location_id"].startswith("1598") for i in body["items"]))

    def test_empty_search_returns_no_items(self):
        self.assertEqual(self.api.get("/api/v1/sites?q=")[:2],
                         (200, {"snapshot_id": "gis_2026_11_08", "items": [], "next_offset": None}))
        self.assertEqual(self.api.get("/api/v1/sites?q=999999999999")[1]["items"], [])

    def test_stable_paging_covers_the_catalog_once(self):
        seen, offset, pages = [], 0, 0
        while offset is not None:
            status, body, _ = self.api.get(f"/api/v1/sites?limit=100&offset={offset}")
            self.assertEqual(status, 200)
            self.assertLessEqual(len(body["items"]), 100)
            seen += [i["location_id"] for i in body["items"]]
            offset, pages = body["next_offset"], pages + 1
        self.assertEqual(len(seen), 2263)
        self.assertEqual(seen, sorted(seen))  # Location ID string order
        self.assertEqual(len(set(seen)), len(seen))
        self.assertEqual(self.api.get("/api/v1/sites")[1]["next_offset"], 25)  # default limit
        self.assertEqual(self.api.get("/api/v1/sites?offset=2300")[1]["items"], [])

    def test_review_queue_keeps_unranked_sites_in_contract_order(self):
        _, body, _ = self.api.get("/api/v1/sites?review=needs_review&limit=100")
        items = body["items"]
        self.assertEqual(len(items), 13)
        self.assertTrue(all(i["official_category"] is None and i["review_reasons"] == ["no_official_priority"]
                            and i["predicted_category"] for i in items))
        order = {"High": 0, "Medium": 1, "Low": 2, None: 3}
        keys = [(order[i["predicted_category"]], i["location_id"]) for i in items]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(self.api.get("/api/v1/sites?review=changed")[1]["items"], [])

    def test_export_matches_catalog_and_shape(self):
        status, body, _ = self.api.get("/api/v1/sites/export")
        self.assertEqual(status, 200)
        shape = example("/api/v1/sites/export")
        self.assertEqual({k: body[k] for k in shape if k != "items"}, {k: v for k, v in shape.items() if k != "items"})
        self.assertEqual(len(body["items"]), 2263)
        by_id = {i["location_id"]: i for i in body["items"]}
        for item in shape["items"]:
            self.assertEqual(by_id[item["location_id"]], item)
        no_pin = [i for i in body["items"] if i["coordinates"] is None]
        self.assertEqual(len(no_pin), 197)
        _, detail, _ = self.api.get(f"/api/v1/sites/{no_pin[0]['location_id']}/prediction")
        self.assertIsNone(detail["site"]["coordinates"])  # still served without a map pin
        self.assertTrue(all(set(i) == set(shape["items"][0]) for i in body["items"]))

    def test_invalid_and_unknown_requests_use_the_error_shape(self):
        self.assertError("/api/v1/sites/9999999999/prediction", 404, "site_not_found")
        for path in ("/api/v1/sites/abc/prediction", "/api/v1/sites/1234567890123/prediction",
                     "/api/v1/sites?q=abc", "/api/v1/sites?limit=0", "/api/v1/sites?limit=101",
                     "/api/v1/sites?limit=ten", "/api/v1/sites?offset=-1", "/api/v1/sites?offset=100001",
                     "/api/v1/sites?review=all"):
            self.assertError(path, 400, "invalid_request")
        self.assertError("/api/v1/nothing", 404, "invalid_request")

    def test_write_routes_are_not_available_in_this_release(self):
        self.assertError("/api/v1/admin/jobs/1", 503, "service_unavailable")
        status, body, _ = self.api.get("/api/v1/admin/refresh", method="POST")
        self.assertEqual((status, body["error"]["code"]), (503, "service_unavailable"))

    def test_cors_only_for_allowlisted_origins(self):
        _, _, headers = self.api.get("/healthz", headers={"Origin": ORIGIN})
        self.assertEqual(headers["Access-Control-Allow-Origin"], ORIGIN)
        _, _, headers = self.api.get("/healthz", headers={"Origin": "https://evil.example"})
        self.assertIsNone(headers["Access-Control-Allow-Origin"])

    def test_responses_do_not_leak_internals(self):
        _, body, _ = self.api.get("/api/v1/sites/export")
        text = json.dumps(body)
        for secret in ("/Users", "pickle", "bundle", "sqlite", "development", "test_sites"):
            self.assertNotIn(secret, text)


class ReleaseFailureTest(unittest.TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.tmp = Path(tempfile.mkdtemp())
        self.release = self.tmp / "release"
        shutil.copytree(RELEASE, self.release)
        meta = json.loads((self.release / "release.json").read_text())
        meta["files"]["serving_database"]["path"] = str(self.release / "serving.sqlite")
        self.meta = meta
        self.write()

    def tearDown(self):
        logging.disable(logging.NOTSET)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self):
        (self.release / "release.json").write_text(json.dumps(self.meta))

    def assertUnavailable(self):
        api = Server(self.release)
        try:
            self.assertIsNone(api.release)
            for path in ("/healthz", "/api/v1/sites", "/api/v1/sites/159818/prediction", "/api/v1/sites/export"):
                status, body, _ = api.get(path)
                self.assertEqual((status, body["error"]["code"]), (503, "service_unavailable"), path)
                self.assertNotIn(str(self.tmp), json.dumps(body))
        finally:
            api.close()

    def test_copied_release_is_served(self):
        api = Server(self.release)
        try:
            self.assertEqual(api.get("/healthz")[0], 200)
        finally:
            api.close()

    def test_tampered_serving_database_is_refused(self):
        with sqlite3.connect(self.release / "serving.sqlite") as db:
            db.execute("UPDATE serving_sites SET official_category='High' WHERE location_id='159818'")
        db.close()
        self.assertUnavailable()

    def test_wrong_model_checksum_is_refused(self):
        self.meta["files"]["model_bundle"]["sha256"] = "0" * 64
        self.write()
        self.assertUnavailable()

    def test_mismatched_dataset_version_is_refused(self):
        self.meta["dataset_version"] = "latest_v2"
        self.write()
        self.assertUnavailable()

    def test_old_release_schema_is_refused(self):
        self.meta["release_schema"] = "1"
        self.write()
        self.assertUnavailable()

    def test_missing_file_and_bad_json_are_refused(self):
        (self.release / "serving.sqlite").unlink()
        self.assertUnavailable()
        (self.release / "release.json").write_text("{not json")
        self.assertUnavailable()

    def test_smoke_check_failure_is_refused(self):
        self.meta["reference_predictions"][0]["predicted_category"] = "High"
        self.write()
        self.assertUnavailable()
        self.meta["reference_predictions"] = []
        self.write()
        self.assertUnavailable()

    def test_previous_release_is_served_when_the_active_one_fails(self):
        self.meta["files"]["model_bundle"]["sha256"] = "0" * 64
        self.write()
        api = Server(self.release, fallback_dir=RELEASE)
        try:
            self.assertEqual(api.get("/healthz")[0], 200)
            self.assertEqual(api.get("/api/v1/sites/159818/prediction")[1]["snapshot_id"], "gis_2026_11_08")
        finally:
            api.close()

    def test_catalog_must_cover_the_feature_rows(self):
        with sqlite3.connect(self.release / "serving.sqlite") as db:
            db.execute("DELETE FROM serving_sites WHERE location_id='159818'")
        db.close()
        self.meta["files"]["serving_database"]["sha256"] = build_serving_release.sha256(self.release / "serving.sqlite")
        self.write()
        self.assertUnavailable()


class StaticAndSignInTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.CRITICAL)
        cls.tmp = Path(tempfile.mkdtemp())
        cls.ui = cls.tmp / "ui"
        (cls.ui / "assets").mkdir(parents=True)
        (cls.ui / "index.html").write_text("<!DOCTYPE html><title>UI</title>")
        (cls.ui / "assets" / "app.js").write_text("console.log('ui')")
        (cls.tmp / "secret.txt").write_text("outside the UI folder")
        cls.credentials = cls.tmp / "viewers.json"
        serve_api.add_viewer(cls.credentials, "viewer1", "correct horse battery")
        cls.api = Server(RELEASE, static_dir=cls.ui, viewer_credentials=cls.credentials)

    @classmethod
    def tearDownClass(cls):
        cls.api.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)
        logging.disable(logging.NOTSET)

    def auth(self, user="viewer1", password="correct horse battery"):
        import base64
        return {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}

    def raw(self, path, headers=None):
        request = urllib.request.Request(self.api.base + path, headers=headers or {})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, response.read(), response.headers
        except urllib.error.HTTPError as err:
            return err.code, err.read(), err.headers

    def test_credentials_file_holds_only_salted_hashes(self):
        text = self.credentials.read_text()
        self.assertNotIn("correct horse", text)
        self.assertIn("pbkdf2_sha256$", text)
        self.assertEqual(self.credentials.stat().st_mode & 0o777, 0o600)

    def test_sign_in_required_except_for_readiness(self):
        self.assertEqual(self.api.get("/healthz")[0], 200)
        for path in ("/", "/api/v1/sites", "/api/v1/sites/159818/prediction", "/api/v1/sites/export"):
            status, body, headers = self.api.get(path)
            self.assertEqual((status, body["error"]["code"]), (401, "authentication_required"), path)
            self.assertIn("Basic", headers["WWW-Authenticate"])
        for bad in (self.auth(password="wrong password"), self.auth(user="nobody"),
                    {"Authorization": "Basic !!!"}, {"Authorization": "Bearer x"}):
            self.assertEqual(self.api.get("/api/v1/sites", headers=bad)[0], 401)
        status, body, _ = self.api.get("/api/v1/sites/159818/prediction", headers=self.auth())
        self.assertEqual((status, body["predicted_category"]), (200, "Medium"))
        self.assertEqual(self.api.get("/api/v1/admin/refresh", method="POST")[0], 401)

    def test_ui_files_and_app_routes(self):
        status, body, headers = self.raw("/", self.auth())
        self.assertEqual((status, body), (200, b"<!DOCTYPE html><title>UI</title>"))
        self.assertTrue(headers["Content-Type"].startswith("text/html"))
        self.assertEqual(self.raw("/assets/app.js", self.auth())[1], b"console.log('ui')")
        self.assertEqual(self.raw("/sites/159818", self.auth())[1], b"<!DOCTYPE html><title>UI</title>")
        self.assertEqual(self.raw("/missing.png", self.auth())[0], 404)
        self.assertEqual(self.raw("/api/v2/sites", self.auth())[0], 404)  # API typos never return the UI

    def test_paths_outside_the_ui_folder_are_refused(self):
        for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt", "/%2e%2e%2fsecret.txt"):
            status, body, _ = self.raw(path, self.auth())
            self.assertNotIn(b"outside the UI folder", body, path)
            self.assertIn(status, (200, 404), path)


class CheckApiTest(unittest.TestCase):
    def test_check_script_passes_against_the_release(self):
        import contextlib
        import io
        import check_api
        logging.disable(logging.CRITICAL)
        api = Server(RELEASE)
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = check_api.main([api.base])
            self.assertEqual(code, 0, out.getvalue())
            self.assertIn("All checks passed.", out.getvalue())
        finally:
            api.close()
            logging.disable(logging.NOTSET)


class ReleaseBuildTest(unittest.TestCase):
    @NEEDS_WAREHOUSE
    def test_rebuild_reproduces_the_committed_catalog(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            meta = build_serving_release.build(output=tmp / "release")
            self.assertEqual((meta["catalog_sites"], meta["sites_with_coordinates"]), (2263, 2066))
            new_db = sqlite3.connect(tmp / "release" / "serving.sqlite")
            old_db = sqlite3.connect(RELEASE / "serving.sqlite")
            for query in ("SELECT * FROM serving_sites ORDER BY location_id",
                          "SELECT * FROM ml_features ORDER BY location_id"):
                self.assertEqual(new_db.execute(query).fetchall(), old_db.execute(query).fetchall())
            new_db.close()
            old_db.close()
            committed = json.loads((RELEASE / "release.json").read_text())
            self.assertEqual(meta["warehouse"]["ml_tables"], committed["warehouse"]["ml_tables"])
            self.assertEqual(meta["reference_predictions"], committed["reference_predictions"])
            with self.assertRaises(SystemExit):
                build_serving_release.build(output=tmp / "release")  # never overwritten
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
