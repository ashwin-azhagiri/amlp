import io
import json
import sqlite3
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _folder in ("data_build", "training", "app/server"):
    sys.path.insert(0, str(ROOT / _folder))
import compare_gis_snapshots as cgs
import stage_gis_import as sgi

OWP_COLUMNS = ["OWPStatus", "ProjName", "SiteName", "SiteID", "TypeID", "CountWells", "CountUnplu",
               "PrioritySc", "PriorityRk", "BasinName", "Latitude", "Longitude", "APInumber"]
WELL_COLUMNS = ["API_County", "API_Seq", "Loc_ID", "Spud_Date", "Max_MD", "Max_TVD", "Well_Class",
                "Ground_Ele", "Facil_Stat", "Stat_Date"]


def owp(site, status, **values):
    row = dict.fromkeys(OWP_COLUMNS, "")
    row.update(SiteID=site, TypeID="Location ID", OWPStatus=status, Latitude="39.1", Longitude="-104.1")
    row.update(values)
    return row


def site_row(site, status="Planned", score="50", rank="Medium", unplugged="1", **values):
    return owp(site, status, PrioritySc=score, PriorityRk=rank, CountUnplu=unplugged,
               CountWells="1", BasinName="Denver-Julesburg", ProjName="P", **values)


def well(site, api, status="Unplugged", **values):
    return owp(site, status, APInumber=api, **values)


def gis_well(loc, county="1", seq="1", md="5000"):
    return {"API_County": county, "API_Seq": seq, "Loc_ID": loc, "Spud_Date": "19800101",
            "Max_MD": md, "Max_TVD": "4900", "Well_Class": "OW",
            "Ground_Ele": "5200", "Facil_Stat": "SI", "Stat_Date": "2020-01-01"}


def dbf_bytes(columns, rows):
    width = 40
    header_len = 32 + 32 * len(columns) + 1
    out = io.BytesIO()
    out.write(struct.pack("<BBBBIHH20x", 3, 126, 12, 9, len(rows), header_len, 1 + width * len(columns)))
    for name in columns:
        out.write(struct.pack("<11sc4xBB14x", name.encode(), b"C", width, 0))
    out.write(b"\r")
    for row in rows:
        out.write(b" " + b"".join(str(row.get(c, "")).ljust(width)[:width].encode("latin1") for c in columns))
    out.write(b"\x1a")
    return out.getvalue()


def write_pair(folder, owp_rows, well_rows=None, drop_part=None, extra_member=None, owp_columns=None):
    folder.mkdir(parents=True)
    well_rows = well_rows or [gis_well("999999", seq="99")]
    for name, stem, columns, rows in (("OWP_SHP.ZIP", "OWP_Shapefile", owp_columns or OWP_COLUMNS, owp_rows),
                                      ("WELLS_SHP.ZIP", "Wells", WELL_COLUMNS, well_rows)):
        with zipfile.ZipFile(folder / name, "w") as archive:
            archive.writestr(f"{stem}.dbf", dbf_bytes(columns, rows))
            for ext in (".shp", ".shx", ".prj"):
                if ext != drop_part:
                    archive.writestr(stem + ext, b"x")
            if extra_member:
                archive.writestr(extra_member, b"x")


class BuildSitesTest(unittest.TestCase):
    def test_site_and_well_rows_collapse_to_one_record(self):
        sites, counts, problems = cgs.build_sites(
            [site_row("100001"), well("100001", "001-00001"), well("100001", "001-00002", "Plugged")],
            [gis_well("100001", seq="3")])
        self.assertEqual(problems, [])
        site = sites["100001"]
        self.assertTrue(site["in_open_catalog"])
        self.assertEqual(site["program_status"], "Planned")
        self.assertEqual((site["owp_unplugged_wells"], site["owp_plugged_wells"]), (1, 1))
        self.assertEqual(site["well_membership"], "0500100001;0500100002;0500100003")
        self.assertEqual(site["coordinates"], (39.1, -104.1))

    def test_location_ids_stay_strings_and_invalid_ids_block(self):
        sites, counts, problems = cgs.build_sites(
            [site_row("0100001"), site_row("ABC123"), site_row(""), site_row("1234567890123")], [])
        self.assertEqual(list(sites), ["0100001"])  # leading zero kept, never reformatted
        self.assertEqual(counts["owp_rows_invalid_location_id"], 3)
        self.assertTrue(all(p["blocking"] for p in problems))

    def test_coordinates_only_when_one_distinct_point(self):
        sites, _, _ = cgs.build_sites(
            [site_row("1"), well("1", "001-1", Latitude="39.2", Longitude="-104.2"),
             site_row("2"), well("2", "001-2"),
             site_row("3", Latitude="95", Longitude="-104.1")], [])
        self.assertIsNone(sites["1"]["coordinates"])               # two distinct points
        self.assertEqual(sites["2"]["coordinates"], (39.1, -104.1))  # same point on every row
        self.assertIsNone(sites["3"]["coordinates"])               # invalid latitude

    def test_conflicts_block_only_for_open_sites(self):
        _, _, problems = cgs.build_sites(
            [site_row("1", score="50"), site_row("1", status="In_Progress", score="70", rank="High"),
             site_row("2", status="Completed", score="50"), site_row("2", status="Completed", score="30",
                                                                       rank="Low")], [])
        blocking = {p["location_id"] for p in problems if p["blocking"]}
        self.assertEqual(blocking, {"1"})
        self.assertIn("2", {p["location_id"] for p in problems})

    def test_score_category_mismatch_is_reported(self):
        _, _, problems = cgs.build_sites([site_row("1", score="80", rank="Low")], [])
        self.assertEqual(problems[0]["issue"], "score/category mismatch")

    def test_unknowns_stay_null(self):
        sites, _, _ = cgs.build_sites([well("3", "001-1"), site_row("4", unplugged="", rank="", score="")], [])
        self.assertIsNone(sites["3"]["official_category"])
        self.assertIsNone(sites["4"]["remaining_wells"])
        self.assertFalse(sites["3"]["in_open_catalog"])


class CompareTest(unittest.TestCase):
    def test_open_catalog_changes_use_contract_fields(self):
        base, _, _ = cgs.build_sites(
            [site_row("1"), site_row("2"), site_row("3", score="64", rank="Medium"), site_row("4"),
             site_row("5", score="50"), site_row("6"), site_row("7", status="Completed")],
            [gis_well("6", seq="6")])
        fresh, _, _ = cgs.build_sites(
            [site_row("1"), site_row("3", score="65", rank="High"), site_row("4", status="Completed"),
             site_row("5", score="51", status="In_Progress"), site_row("6", unplugged="0"), site_row("8"),
             site_row("7", status="Completed", score="10", rank="Low")],
            [gis_well("6", seq="6", md="5100"), gis_well("6", seq="7")])
        result = cgs.compare_catalogs(base, fresh)
        self.assertEqual(result["added"], ["8"])
        self.assertEqual(result["removed"], ["2", "4"])  # gone, and closed as Completed
        material = {(c["location_id"], c["field"]): (c["before"], c["after"])
                    for c in result["changes"] if c["change_type"] == "changed"}
        self.assertEqual(material[("3", "official_category")], ("Medium", "High"))
        self.assertEqual(material[("6", "remaining_wells")], (1, 0))
        self.assertIn(("6", "well_membership"), material)
        self.assertIn(("6", "well_attributes"), material)
        # Score and program status alone are not material; closed site 7 is out of the catalog.
        self.assertNotIn("5", {sid for sid, _ in material})
        self.assertEqual({c["field"] for c in result["other_changes"] if c["location_id"] == "5"},
                         {"priority_score", "program_status"})
        self.assertNotIn("7", {c["location_id"] for c in result["changes"] + result["other_changes"]})
        summary = cgs.summarize(result)
        self.assertEqual((summary["added_sites"], summary["removed_sites"], summary["changed_sites"]),
                         (1, 2, 2))
        self.assertEqual(summary["other_changes_only_sites"], 1)

    def test_new_inspection_extract_is_refused_until_feature_builder(self):
        with self.assertRaisesRegex(cgs.ImportRejected, "shared feature builder"):
            cgs.compare_catalogs({}, {}, inspections_changed=True)


class StageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.raw, self.staging = self.tmp / "raw", self.tmp / "staging"
        self.database = self.tmp / "amlp.sqlite"
        self.inspections = self.tmp / "Inspections_csv.zip"
        self.inspections.write_bytes(b"extract")
        with sqlite3.connect(self.database) as db:
            db.execute("CREATE TABLE ml_features(dataset_version, location_id, inspection_recency_days, "
                       "recent_inspection_count)")
            db.executemany("INSERT INTO ml_features VALUES ('latest_v1',?,?,?)",
                           [("100001", 2434, 0), ("100002", None, None)])
        db.close()
        write_pair(self.raw / "2026-11-08", [site_row("100001"), site_row("100002", rank="", score="")])

    def stage(self, fresh, **kwargs):
        return sgi.stage("2026-11-08", fresh, self.raw, self.staging, self.database, self.inspections,
                         intake=self.tmp, **kwargs)

    def test_stages_manifest_and_candidate(self):
        write_pair(self.raw / "2026-12-09",
                   [site_row("100001", rank="High", score="70"), site_row("100002", rank="", score=""),
                    site_row("100003", Latitude="40", Longitude="-105"), well("100003", "001-9")])
        result = self.stage("2026-12-09")
        self.assertEqual(result["status"], "staged")
        self.assertEqual(result["snapshot_id"], "gis_2026_12_09")
        self.assertEqual(result["counts"], {"added_sites": 1, "removed_sites": 0, "changed_sites": 1})
        out = self.staging / "gis_2026_12_09"
        manifest = json.loads((out / "manifest.json").read_text())
        for key in ("schema_version", "snapshot_id", "base_snapshot_id", "feature_schema_id", "as_of", "sources"):
            self.assertIn(key, manifest)
        self.assertEqual(manifest["base_snapshot_id"], "gis_2026_11_08")
        self.assertTrue(all(s["sha256"] for s in manifest["sources"]))
        self.assertTrue(manifest["pending"])
        with sqlite3.connect(out / "candidate.sqlite") as db:
            rows = {r[0]: r for r in db.execute("SELECT * FROM serving_sites")}
            changes = db.execute("SELECT location_id, change_type, field FROM site_changes ORDER BY 1").fetchall()
        db.close()
        self.assertEqual(rows["100001"][1:3], ("High", 1))
        self.assertEqual(rows["100001"][5:7], ("2020-03-10", 0))      # carried-forward evidence
        self.assertIsNone(rows["100002"][1])                          # unranked stays NULL
        self.assertIsNone(rows["100003"][3])                          # two distinct points -> no pin
        self.assertIn("inspection_evidence_pending_feature_build", rows["100003"][8])
        self.assertEqual(changes, [("100001", "changed", "official_category"), ("100003", "added", None)])
        self.assertFalse([p for p in self.staging.iterdir() if p.name.startswith(".")])  # no temp dirs

    def test_byte_identical_pair_is_a_successful_duplicate(self):
        (self.raw / "2026-12-09").mkdir()
        for name in cgs.FILES.values():
            (self.raw / "2026-12-09" / name).write_bytes((self.raw / "2026-11-08" / name).read_bytes())
        result = self.stage("2026-12-09")
        self.assertEqual(result["status"], "duplicate")
        self.assertEqual(result["snapshot_id"], "gis_2026_11_08")
        self.assertEqual(result["counts"]["changed_sites"], 0)
        self.assertFalse(self.staging.exists())

    def test_effective_duplicate_with_different_bytes(self):
        write_pair(self.raw / "2026-12-09", [site_row("100001"), site_row("100002", rank="", score="")],
                   extra_member="OWP_Shapefile.cpg")
        self.assertEqual(self.stage("2026-12-09")["status"], "duplicate")

    def test_repeat_refresh_returns_existing_candidate(self):
        write_pair(self.raw / "2026-12-09", [site_row("100001", unplugged="0"), site_row("100002", rank="", score="")])
        self.assertEqual(self.stage("2026-12-09")["status"], "staged")
        again = self.stage("2026-12-09")
        self.assertEqual(again["status"], "already_staged")
        self.assertEqual(again["counts"]["changed_sites"], 1)

    def test_invalid_imports_write_nothing(self):
        cases = {
            "2026-12-01": (dict(drop_part=".shx"), "missing shapefile parts"),
            "2026-12-02": (dict(extra_member="run.exe"), "unexpected file types"),
            "2026-12-03": (dict(owp_columns=["Other"]), "missing fields"),
        }
        for label, (kwargs, message) in cases.items():
            rows = [{"Other": "x"}] if "owp_columns" in kwargs else [site_row("100001")]
            write_pair(self.raw / label, rows, **kwargs)
            with self.assertRaisesRegex(cgs.ImportRejected, message):
                self.stage(label)
        (self.raw / "2026-12-04").mkdir()
        for name in cgs.FILES.values():
            (self.raw / "2026-12-04" / name).write_bytes(b"<html>error page</html>")
        with self.assertRaisesRegex(cgs.ImportRejected, "not a valid zip"):
            self.stage("2026-12-04")
        self.assertFalse(self.staging.exists())

    def test_blocking_data_problems_reject_the_import(self):
        write_pair(self.raw / "2026-12-09", [site_row("100001", score="50"),
                                             site_row("100001", status="In_Progress", score="90", rank="High")])
        with self.assertRaisesRegex(cgs.ImportRejected, "blocking data problems"):
            self.stage("2026-12-09")
        self.assertFalse(self.staging.exists())

    def test_bad_dates_and_mismatched_base_are_rejected(self):
        with self.assertRaisesRegex(cgs.ImportRejected, "not a YYYY-MM-DD"):
            self.stage("latest")
        with self.assertRaisesRegex(cgs.ImportRejected, "in the future"):
            self.stage("2999-01-01")
        write_pair(self.raw / "2026-12-09", [site_row("100001")])
        with sqlite3.connect(self.database) as db:
            db.execute("INSERT INTO ml_features VALUES ('latest_v1','555555',1,1)")
        db.close()
        with self.assertRaisesRegex(cgs.ImportRejected, "does not reproduce the active catalog"):
            self.stage("2026-12-09")

    def test_missing_or_foreign_database_is_rejected(self):
        write_pair(self.raw / "2026-12-09", [site_row("100001", rank="High", score="70")])
        self.database.unlink()
        with self.assertRaisesRegex(cgs.ImportRejected, "not found"):
            self.stage("2026-12-09")
        sqlite3.connect(self.database).execute("CREATE TABLE notes(x)").connection.close()
        with self.assertRaisesRegex(cgs.ImportRejected, "no readable model features"):
            self.stage("2026-12-09")
        self.assertFalse(self.staging.exists())


@unittest.skipUnless((ROOT / "data/amlp.sqlite").is_file() and (ROOT / "data/raw/colorado_ecmc/2026-11-08").is_dir(),
                     "full database or November GIS pair not available")
class FullDatabaseTest(unittest.TestCase):
    def test_november_pair_reproduces_the_full_database_catalog(self):
        evidence = sgi.base_evidence(ROOT / "data/amlp.sqlite")
        base, _, _ = cgs.load_pair(ROOT / "data/raw/colorado_ecmc/2026-11-08")
        self.assertEqual({k for k, s in base.items() if s["in_open_catalog"]}, set(evidence))
        self.assertEqual(len(evidence), 2263)


if __name__ == "__main__":
    unittest.main()
