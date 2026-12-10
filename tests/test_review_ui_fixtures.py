import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "apps" / "review_ui" / "tools" / "build_fixtures.py"
FIXTURES = ROOT / "apps" / "review_ui" / "src" / "api" / "fixtures.js"

spec = importlib.util.spec_from_file_location("build_fixtures", BUILDER)
build_fixtures = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_fixtures)


class ReviewUiFixtureTests(unittest.TestCase):
    def test_fixtures_match_openapi_contract(self):
        contract = json.loads((ROOT / "docs" / "openapi.json").read_text(encoding="utf-8"))
        expected = build_fixtures.render(build_fixtures.build_fixtures(contract))
        self.assertEqual(
            FIXTURES.read_text(encoding="utf-8"),
            expected,
            "fixtures.js is out of date; run apps/review_ui/tools/build_fixtures.py",
        )

    def test_fixtures_cover_first_deliverable_cases(self):
        contract = json.loads((ROOT / "docs" / "openapi.json").read_text(encoding="utf-8"))
        fixtures = build_fixtures.build_fixtures(contract)
        self.assertEqual(set(fixtures["predictions"]), {"ranked", "unranked", "ranked_changed"})
        self.assertEqual(set(fixtures["jobs"]), {"running", "published", "failed"})
        self.assertIsNone(fixtures["predictions"]["unranked"]["official_category"])
        self.assertIn("site_not_found", fixtures["errors"])


SNAPSHOT_BUILDER = ROOT / "apps" / "review_ui" / "tools" / "build_colorado_snapshot.py"


class ColoradoSnapshotTests(unittest.TestCase):
    def test_snapshot_file_matches_sources(self):
        spec = importlib.util.spec_from_file_location("build_colorado_snapshot", SNAPSHOT_BUILDER)
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        if not builder.DATABASE.exists():
            self.skipTest("data/amlp.sqlite not built; run the full pipeline in docs/DATA_LAYERS.md")
        expected = builder.build()
        actual = json.loads(builder.OUTPUT.read_text(encoding="utf-8"))
        self.assertEqual(
            actual,
            expected,
            "colorado_gis_2026_11_08.json is out of date; run apps/review_ui/tools/build_colorado_snapshot.py",
        )
        items = actual["export"]["items"]
        self.assertEqual(len(items), 2263)
        self.assertEqual(sum(1 for site in items if site["coordinates"]), 2066)
        self.assertEqual(sum(1 for site in items if site["official_category"] is None), 13)


if __name__ == "__main__":
    unittest.main()
