import json
import datetime as dt
import math
import re
import sqlite3
import sys
import unittest
from pathlib import Path

for _folder in ("data_build", "training", "webapp/server"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / _folder))
from harmonize_dashboard import ACTIVITY_SPECS, SUMMARY_SPECS, harmonize_dashboard


def number(value):
    try:
        value = float(str(value).strip())
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


def norm_id(value):
    value = str(value or "").strip()
    return str(int(value)) if value.isdigit() and int(value) > 0 else None


def api(county, sequence):
    county, sequence = str(county or "").strip(), str(sequence or "").strip()
    if county.isdigit() and sequence.isdigit() and len(county) <= 3 and len(sequence) <= 5:
        return "05" + county.zfill(3) + sequence.zfill(5)
    return None


def date(value):
    value = str(value or "").strip()
    for fmt in ["%m/%d/%Y", "%Y-%m-%d"]:
        try:
            return dt.datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def api10(value):
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 8:
        return "05" + digits
    if len(digits) == 10 and digits.startswith("05"):
        return digits
    return None


class DashboardHarmonizationTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("PRAGMA foreign_keys=ON")
        for name, arity, function in [("norm_api", 2, api), ("norm_api10", 1, api10),
                                     ("norm_date", 1, date), ("norm_number", 1, number),
                                     ("norm_id", 1, norm_id)]:
            self.conn.create_function(name, arity, function)
        self.conn.execute("CREATE TABLE meta_sources(source_id TEXT PRIMARY KEY)")
        self.conn.executemany("INSERT INTO meta_sources VALUES (?)", [("dad_supplied",), ("inspections_supplied",)])
        self.conn.execute("CREATE TABLE harm_sites(location_id TEXT PRIMARY KEY)")
        self.conn.executemany("INSERT INTO harm_sites VALUES (?)", [("999",), ("777",)])
        self.conn.execute("CREATE TABLE harm_wells(api10 TEXT PRIMARY KEY)")
        self.conn.execute("""CREATE TABLE harm_inspections(
            inspection_id TEXT PRIMARY KEY,source_id TEXT,doc_num TEXT,
            location_id TEXT,inspection_date TEXT)""")
        self.conn.executemany("INSERT INTO harm_inspections VALUES (?,?,?,?,?)", [
            ("parent123", "inspections_supplied", "123", "999", "2020-01-01"),
            ("parent456a", "inspections_supplied", "456", "999", "2020-01-01"),
            ("parent456b", "inspections_supplied", "456", "777", "2020-01-01"),
        ])
        inspection_columns = ["Doc Number", "Location ID", "County Code", "Sequence Number", "Inspection Date", "Inspection Status", "County", "Municipality", "Corrective Action"]
        self.raw_table("raw_dad_inspection_data", inspection_columns)
        for table, spec in ACTIVITY_SPECS.items():
            cols = set(spec["ids"].values()) | set(spec["dates"].values()) | set(spec["text"].values())
            cols.update(spec.get("api", []))
            if "api10" in spec:
                cols.add(spec["api10"])
            if table == "raw_dad_spills":
                cols.add("Complainant")
            self.raw_table(table, sorted(cols))
        for table, spec in SUMMARY_SPECS.items():
            cols = set(spec["metrics"].values())
            cols.update(spec[k] for k in ["county_name", "county_code", "municipality", "year", "month", "label"] if k in spec)
            self.raw_table(table, sorted(cols))

    def raw_table(self, name, columns):
        quoted = ",".join('"' + c + '" TEXT' for c in columns)
        self.conn.execute(f"""CREATE TABLE {name}(
            _raw_source_id TEXT NOT NULL,_raw_row_number INTEGER NOT NULL,
            _raw_metadata_json TEXT,{quoted},PRIMARY KEY(_raw_source_id,_raw_row_number))""")

    def insert(self, table, row, values):
        columns = ["_raw_source_id", "_raw_row_number"] + list(values)
        quoted = ",".join('"' + c + '"' for c in columns)
        self.conn.execute(f"INSERT INTO {table}({quoted}) VALUES({','.join('?' for _ in columns)})",
                          ["dad_supplied", row] + list(values.values()))

    def seed(self):
        self.insert("raw_dad_inspection_data", 2, {"Doc Number": "123", "Location ID": "321", "County Code": "001", "Sequence Number": "6072", "Inspection Date": "01/01/2021", "Corrective Action": "Action stated"})
        self.insert("raw_dad_inspection_data", 3, {"Doc Number": "124", "Location ID": "bad", "County Code": "bad", "Sequence Number": "6072", "Inspection Date": "bad"})
        self.insert("raw_dad_inspection_data", 4, {"Doc Number": "456", "Location ID": "888", "Inspection Date": "01/01/2020"})
        self.insert("raw_dad_noav", 2, {"Document Number": "13", "Facility ID": "400", "API County Code": "001", "API Sequence Number": "6072", "NOAV Issue Date": "01/02/2020", "Date Of Violation": "01/01/2020"})
        self.insert("raw_dad_notifications", 2, {"Doc Number": "14", "Facility ID": "666", "Location ID": "555", "API County Code": "001", "API Sequence Number": "6072", "Date": "01/03/2020"})
        self.insert("raw_dad_operator_change", 2, {"Facility ID": "777", "API County Code": "001", "API Sequence Number": "6072", "Start Date": "01/04/2020", "End Date": "bad", "Well Status": "SI"})
        self.insert("raw_dad_plugged_wells", 2, {"Facility ID": "778", "API County Code": "001", "API Sequence Number": "6072", "Status Date": "01/05/2020", "Status": "PA"})
        self.insert("raw_dad_spills", 2, {"Doc Number": "15", "Facility ID": "779", "API": "001-06072", "Incident Date": "01/06/2020", "Submit Date": "01/07/2020", "Closed": "Active", "Complainant": "synthetic private contact"})
        self.insert("raw_dad_pending_permits", 2, {"Doc Number": "16", "Related 02A": "987", "County": "Weld"})
        self.insert("raw_dad_spud_data", 2, {"County": "Weld", "Permitted Not Spud": "14", "Spud Last 12Mo": "3"})
        self.insert("raw_dad_production_boe", 2, {"County": "Weld", "Municipality": "Town", "Year": "2024", "Month": "03", "Prod Date": "March 2024", "Oil": "3.5", "Gas": "not measured", "Water": ""})
        self.insert("raw_dad_inspection_required_hr", 2, {"County Code": "001", "NotInspected": "8"})
        self.insert("raw_dad_inspection_completed_hr", 2, {"County Code": "001", "Inspected": "2"})

    def tearDown(self):
        self.conn.close()

    def test_grains_links_unknown_asof_and_lineage(self):
        self.seed()
        counts = harmonize_dashboard(self.conn)
        self.assertEqual(counts, {"harm_dad_inspection_observations": 3, "harm_dad_activity_observations": 6, "harm_dad_county_summaries": 4})
        row = self.conn.execute("SELECT location_id,api10,parent_inspection_id,parent_match_count,quality_flags FROM harm_dad_inspection_observations WHERE raw_row_number=2").fetchone()
        self.assertEqual(row[:4], ("321", "0500106072", "parent123", 1))
        self.assertIn("parent_location_disagreement", row[4])
        self.assertIn("parent_date_disagreement", row[4])
        ambiguous = self.conn.execute("SELECT parent_inspection_id,parent_match_count,quality_flags FROM harm_dad_inspection_observations WHERE raw_row_number=4").fetchone()
        self.assertEqual(ambiguous[:2], (None, 2))
        self.assertIn("ambiguous_parent_inspection", ambiguous[2])
        noav = self.conn.execute("SELECT location_id,facility_id,doc_num FROM harm_dad_activity_observations WHERE record_kind='noav'").fetchone()
        self.assertEqual(noav, (None, "400", "13"))
        self.assertIsNone(self.conn.execute("SELECT 1 FROM harm_sites WHERE location_id='400'").fetchone())
        notification = self.conn.execute("SELECT location_id,facility_id FROM harm_dad_activity_observations WHERE record_kind='notification'").fetchone()
        self.assertEqual(notification, ("555", "666"))
        spill = self.conn.execute("SELECT api10,closed_raw,incident_date,submitted_date FROM harm_dad_activity_observations WHERE record_kind='spill_incident'").fetchone()
        self.assertEqual(spill, ("0500106072", "Active", "2020-01-06", "2020-01-07"))
        columns = [r[1] for r in self.conn.execute("PRAGMA table_info(harm_dad_activity_observations)")]
        self.assertNotIn("Complainant", columns)
        for record in self.conn.execute("SELECT * FROM harm_dad_activity_observations"):
            self.assertNotIn("synthetic private contact", record)
        production = self.conn.execute("SELECT report_period,report_label_raw,asof_date,metrics_json,quality_flags FROM harm_dad_county_summaries WHERE summary_kind='production_boe'").fetchone()
        self.assertEqual(production[:3], ("2024-03", "March 2024", None))
        self.assertEqual(json.loads(production[3]), {"oil": 3.5, "gas": None, "water": None})
        self.assertIn("invalid_metric_gas", production[4])
        county = self.conn.execute("SELECT county_name,county_code FROM harm_dad_county_summaries WHERE summary_kind='high_risk_inspection_completed'").fetchone()
        self.assertEqual(county, (None, "001"))
        self.assertFalse(self.conn.execute("PRAGMA foreign_key_check").fetchall())
        self.assertEqual(harmonize_dashboard(self.conn), counts)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "Invalid DAD source-row lineage"):
            self.conn.execute("""INSERT INTO harm_dad_activity_observations
                (source_id,raw_table,raw_row_number,record_kind,native_grain,quality_flags)
                VALUES('dad_supplied','raw_dad_noav',99,'noav','source enforcement notice record','')""")

    def test_caller_rollback_is_preserved(self):
        self.seed()
        self.conn.execute("SAVEPOINT caller")
        harmonize_dashboard(self.conn)
        self.conn.execute("ROLLBACK TO caller")
        self.conn.execute("RELEASE caller")
        self.assertIsNone(self.conn.execute("SELECT name FROM sqlite_master WHERE name='harm_dad_county_summaries'").fetchone())
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM raw_dad_spud_data").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
