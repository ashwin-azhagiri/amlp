"""Backend acceptance checks from API.md, run over real HTTP against the full application database."""
import json
import logging
import datetime
import random
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _folder in ("data_build", "training", "webapp/server"):
    sys.path.insert(0, str(ROOT / _folder))
import serve_api  # noqa: E402
import serving  # noqa: E402
from predict import predict  # noqa: E402

# The full application database (docs/DATA_LAYERS.md). It is generated, not tracked;
# checks that need it are skipped until it has been built with the onboarding commands.
WAREHOUSE = ROOT / "data/amlp.sqlite"
MODEL_DIR = ROOT / "artifacts/latest_v1"
NEEDS_WAREHOUSE = unittest.skipUnless(WAREHOUSE.is_file(), "full database data/amlp.sqlite not built")
OPENAPI = json.loads((ROOT / "docs/openapi.json").read_text())
ORIGIN = "http://localhost:5173"


def example(path, name=None):
    content = OPENAPI["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]
    return content["examples"][name]["value"] if name else content["example"]


class Server:
    def __init__(self, database=WAREHOUSE, model_dir=MODEL_DIR, **kwargs):
        self.server, self.release = serve_api.make_server(database, model_dir, port=0,
                                                          allowed_origins=[ORIGIN], **kwargs)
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


@NEEDS_WAREHOUSE
class ReadApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        logging.disable(logging.CRITICAL)
        cls.api = Server()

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

    def test_predictions_match_the_saved_cli(self):
        ids = [i["location_id"] for i in self.api.get("/api/v1/sites/export")[1]["items"]]
        sample = ["159818", "312749"] + random.Random(7).sample(ids, 20)
        for location_id in sample:
            cli = predict(WAREHOUSE, MODEL_DIR, location_id)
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

    def test_evidence_matches_the_model_features_for_every_site(self):
        cutoff = datetime.date.fromisoformat(serving.GIS_AS_OF)
        with sqlite3.connect(f"file:{WAREHOUSE}?mode=ro", uri=True) as db:
            features = db.execute("SELECT location_id, inspection_recency_days, recent_inspection_count "
                                  "FROM ml_features WHERE dataset_version='latest_v1'").fetchall()
        db.close()
        self.assertEqual(len(features), 2263)
        for location_id, recency, recent in features:
            evidence = self.api.release.prediction(location_id)["evidence"]
            last = evidence["last_inspection_date"]
            days = None if last is None else (cutoff - datetime.date.fromisoformat(last)).days
            self.assertEqual((days, evidence["inspection_count_3y"]), (recency, recent), location_id)

    def test_site_and_well_details_for_every_site(self):
        _, body, _ = self.api.get("/api/v1/sites/export")
        with_wells = 0
        for site in body["items"]:
            wells = self.api.release.prediction(site["location_id"])["wells"]
            self.assertEqual(site["state"], "Colorado")
            self.assertEqual(site["well_apis"], [w["api"] for w in wells], site["location_id"])
            self.assertEqual(site["well_apis"], sorted(set(site["well_apis"])))
            self.assertTrue(all(re.match(r"^05-[0-9]{3}-[0-9]{5}$", a) for a in site["well_apis"]))
            self.assertEqual(site["county"] is not None, bool(wells), site["location_id"])  # no multi-county sites
            for well in wells:
                self.assertEqual(set(well), {"api", "well_name", "operator", "status"})
                self.assertNotIn(well["operator"], ("", "UNKNOWN"))
            with_wells += bool(wells)
        self.assertEqual(with_wells, 2163)
        self.assertTrue(all(i["site_name"] for i in body["items"]))
        wells = self.api.get("/api/v1/sites/312749/prediction")[1]["wells"]
        self.assertEqual(wells, [{"api": "05-081-05086", "well_name": "ILES DOME UNIT 25",
                                  "operator": "POC-I LLC", "status": "SI"}])

    def test_display_details_are_never_model_features(self):
        self.assertFalse(set(serving.DISPLAY_ONLY_FIELDS) & set(serving.FEATURES))
        with mock.patch.object(serving, "FEATURES", [*serving.FEATURES, "operator"]):
            with self.assertRaisesRegex(serving.ReleaseError, "display-only"):
                serving.Release(WAREHOUSE, MODEL_DIR)

    def test_official_score_is_served_and_matches_the_category(self):
        _, body, _ = self.api.get("/api/v1/sites/export")
        scored = [i for i in body["items"] if i["official_score"] is not None]
        self.assertEqual(len(scored), 2250)
        self.assertTrue(all(i["official_category"] for i in scored))
        ranges = {c: [i["official_score"] for i in scored if i["official_category"] == c] for c in serving.CATEGORIES}
        self.assertLess(max(ranges["Low"]), min(ranges["Medium"]))  # published score bands do not overlap
        self.assertLess(max(ranges["Medium"]), min(ranges["High"]))
        self.assertIn("official_score", serving.DISPLAY_ONLY_FIELDS)

    def test_inspections_example_matches_openapi_exactly(self):
        status, body, _ = self.api.get("/api/v1/sites/312749/inspections?limit=2")
        self.assertEqual((status, body), (200, example("/api/v1/sites/{location_id}/inspections")))

    def test_inspection_pages_cover_the_history_once_newest_first(self):
        for location_id in ("312749", "324634", "159818"):
            summary = self.api.get(f"/api/v1/sites/{location_id}/prediction")[1]["inspection_summary"]
            seen, kinds, results, offset = [], {}, {}, 0
            while offset is not None:
                status, body, _ = self.api.get(f"/api/v1/sites/{location_id}/inspections?limit=20&offset={offset}")
                self.assertEqual(status, 200)
                self.assertLessEqual(len(body["items"]), 20)
                self.assertEqual(body["total"], summary["inspection_count"])
                for item in body["items"]:
                    seen.append((item["inspection_date"], item["document_number"]))
                    for f in item["findings"]:
                        kinds[f["kind"]] = kinds.get(f["kind"], 0) + 1
                        if f["result_code"]:
                            results[f["result_code"]] = results.get(f["result_code"], 0) + 1
                        self.assertNotEqual(f["kind"], "wellnamestatuses")
                offset = body["next_offset"]
            self.assertEqual(len(seen), summary["inspection_count"], location_id)
            self.assertEqual(len(set(seen)), len(seen))
            dates = [d for d, _ in seen if d]
            self.assertEqual(dates, sorted(dates, reverse=True))
            self.assertEqual((kinds, results), (summary["finding_counts"], summary["result_counts"]), location_id)
            if seen:
                self.assertEqual((dates[-1], dates[0]),
                                 (summary["first_inspection_date"], summary["last_inspection_date"]))

    def test_inspection_route_errors(self):
        self.assertError("/api/v1/sites/9999999999/inspections", 404, "site_not_found")
        for path in ("/api/v1/sites/abc/inspections", "/api/v1/sites/312749/inspections?limit=0",
                     "/api/v1/sites/312749/inspections?limit=21", "/api/v1/sites/312749/inspections?offset=x"):
            self.assertError(path, 400, "invalid_request")
        site = next(i for i in self.api.get("/api/v1/sites/export")[1]["items"]
                    if self.api.release.prediction(i["location_id"])["inspection_summary"]["inspection_count"] == 0)
        body = self.api.get(f"/api/v1/sites/{site['location_id']}/inspections")[1]
        self.assertEqual((body["total"], body["items"], body["next_offset"]), (0, [], None))

    def test_invalid_remaining_well_count_is_served_as_null(self):
        site = self.api.get("/api/v1/sites/384593/prediction")[1]["site"]  # source: 1 remaining of 0 wells
        self.assertIsNone(site["remaining_wells"])


class ReleaseFailureTest(unittest.TestCase):
    """The server refuses a database or model that fails its checks and never leaks why."""

    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        logging.disable(logging.NOTSET)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def assertUnavailable(self, database=WAREHOUSE, model_dir=MODEL_DIR):
        api = Server(database, model_dir)
        try:
            self.assertIsNone(api.release)
            for path in ("/healthz", "/api/v1/sites", "/api/v1/sites/159818/prediction", "/api/v1/sites/export"):
                status, body, _ = api.get(path)
                self.assertEqual((status, body["error"]["code"]), (503, "service_unavailable"), path)
                self.assertNotIn(str(self.tmp), json.dumps(body))
        finally:
            api.close()

    def model_copy(self):
        model_dir = self.tmp / "model"
        shutil.copytree(MODEL_DIR, model_dir)
        return model_dir

    def test_missing_database_is_refused(self):
        self.assertUnavailable(self.tmp / "missing.sqlite")

    def test_non_application_database_is_refused(self):
        sqlite3.connect(self.tmp / "other.sqlite").execute("CREATE TABLE notes(x)").connection.close()
        self.assertUnavailable(self.tmp / "other.sqlite")
        (self.tmp / "junk.sqlite").write_bytes(b"not a database")
        self.assertUnavailable(self.tmp / "junk.sqlite")

    def test_incomplete_pipeline_is_refused(self):
        db = sqlite3.connect(self.tmp / "partial.sqlite")
        db.execute("CREATE TABLE meta_pipeline_state(key TEXT, value TEXT)")
        db.executemany("INSERT INTO meta_pipeline_state VALUES(?,?)",
                       [("raw", "complete"), ("harmonized", "complete"), ("ml", "running")])
        db.commit()
        db.close()
        self.assertUnavailable(self.tmp / "partial.sqlite")

    @NEEDS_WAREHOUSE
    def test_wrong_model_checksum_is_refused(self):
        model_dir = self.model_copy()
        results = json.loads((model_dir / "results.json").read_text())
        results["artifact_sha256"] = "0" * 64
        (model_dir / "results.json").write_text(json.dumps(results))
        self.assertUnavailable(model_dir=model_dir)

    @NEEDS_WAREHOUSE
    def test_missing_or_unreadable_model_is_refused(self):
        model_dir = self.model_copy()
        (model_dir / "results.json").write_text("{not json")
        self.assertUnavailable(model_dir=model_dir)
        (model_dir / "bundle.pkl").unlink()
        self.assertUnavailable(model_dir=model_dir)

    @NEEDS_WAREHOUSE
    def test_fallback_database_is_served_when_the_active_one_fails(self):
        api = Server(self.tmp / "missing.sqlite", fallback_database=WAREHOUSE)
        try:
            self.assertEqual(api.get("/healthz")[0], 200)
            self.assertEqual(api.get("/api/v1/sites/159818/prediction")[1]["snapshot_id"], "gis_2026_11_08")
        finally:
            api.close()

    @NEEDS_WAREHOUSE
    def test_readiness_fails_when_the_database_goes_away(self):
        api = Server()
        try:
            self.assertEqual(api.get("/healthz")[0], 200)
            api.release.database = self.tmp / "gone.sqlite"  # as if the file were removed after startup
            status, body, _ = api.get("/healthz")
            self.assertEqual((status, body["error"]["code"]), (503, "service_unavailable"))
            status, body, _ = api.get("/api/v1/sites/159818/prediction")
            self.assertEqual((status, body["error"]["code"]), (503, "service_unavailable"))
            self.assertNotIn(str(self.tmp), json.dumps(body))
        finally:
            api.close()


@NEEDS_WAREHOUSE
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
        cls.api = Server(static_dir=cls.ui, viewer_credentials=cls.credentials)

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


@NEEDS_WAREHOUSE
class CheckApiTest(unittest.TestCase):
    def test_check_script_passes_against_the_database(self):
        import contextlib
        import io
        import check_api
        logging.disable(logging.CRITICAL)
        api = Server()
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = check_api.main([api.base])
            self.assertEqual(code, 0, out.getvalue())
            self.assertIn("All checks passed.", out.getvalue())
        finally:
            api.close()
            logging.disable(logging.NOTSET)


if __name__ == "__main__":
    unittest.main()
