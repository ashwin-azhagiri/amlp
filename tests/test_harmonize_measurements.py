import datetime as dt
import math
import re
import sqlite3
import sys
import unittest
from pathlib import Path

for _folder in ("data_build", "training", "webapp/server"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / _folder))

from harmonize_measurements import MIT_NUMBERS, PRODUCTION_NUMBERS, harmonize_measurements


def number(value):
    try:
        result = float(str(value).strip())
        return result if math.isfinite(result) else None
    except (ValueError, TypeError):
        return None


def norm_id(value):
    text = str(value or "").strip()
    return str(int(text)) if text.isdigit() and int(text) > 0 else None


def api(county, sequence):
    county, sequence = str(county or "").strip(), str(sequence or "").strip()
    if county.isdigit() and sequence.isdigit() and len(county) <= 3 and len(sequence) <= 5:
        return "05" + county.zfill(3) + sequence.zfill(5)
    return None


def date(value):
    text = str(value or "").strip()
    for fmt in ("%Y%m%d", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            pass
    serial = number(text)
    if serial is not None and 1 < serial < 100000:
        return (dt.datetime(1899, 12, 30) + dt.timedelta(days=serial)).date().isoformat()
    return None


def timestamp(value):
    text = str(value or "").strip()
    for fmt in ("%m/%d/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return dt.datetime.strptime(text, fmt).isoformat()
        except ValueError:
            pass
    return None


class MeasurementHarmonizationTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("PRAGMA foreign_keys=ON")
        for name, arity, function in [("norm_api", 2, api), ("norm_date", 1, date),
                                     ("norm_datetime", 1, timestamp), ("norm_number", 1, number),
                                     ("norm_id", 1, norm_id)]:
            self.conn.create_function(name, arity, function)
        self.conn.execute("CREATE TABLE meta_sources(source_id TEXT PRIMARY KEY)")
        self.conn.executemany("INSERT INTO meta_sources VALUES (?)", [("mit",), ("prod_a",), ("prod_b",)])
        self.conn.execute("CREATE TABLE harm_wells(api10 TEXT PRIMARY KEY)")
        self.mit_columns = ["ApiCountyCode", "ApiSequenceNumber", "DocumentNumber", "TestDate", "ReceiveDate", "SubmitDate", "StatusDate", "WellTestStatus", "FormStatus", "TestType"] + list(MIT_NUMBERS.values())
        self.production_columns = ["ApiCountyCode", "ApiSequenceNumber", "DocNum", "FacilityId", "ApiSidetrack", "FormationCode", "ReportYear", "ReportMonth", "AcceptedDate", "Revised", "WellStatus"] + list(PRODUCTION_NUMBERS.values())
        for table, columns in [("raw_mit", self.mit_columns), ("raw_production_reports", self.production_columns)]:
            self.conn.execute(f'''CREATE TABLE {table} (
                _raw_source_id TEXT NOT NULL, _raw_row_number INTEGER NOT NULL,
                _raw_metadata_json TEXT,
                {', '.join('"' + c + '" TEXT' for c in columns)},
                PRIMARY KEY(_raw_source_id, _raw_row_number))''')

    def tearDown(self):
        self.conn.close()

    def insert(self, table, source, row_number, values):
        columns = ["_raw_source_id", "_raw_row_number"] + list(values)
        self.conn.execute(f'''INSERT INTO {table} ({', '.join('"' + c + '"' for c in columns)})
                              VALUES ({', '.join('?' for _ in columns)})''', [source, row_number] + list(values.values()))

    def seed(self):
        self.insert("raw_mit", "mit", 2, {
            "ApiCountyCode": "1", "ApiSequenceNumber": "6072", "DocumentNumber": "123",
            "TestDate": "43831", "ReceiveDate": "01/02/2020", "SubmitDate": "01/03/2020",
            "StatusDate": "01/04/2020", "WellTestStatus": "SI", "FormStatus": "APPROVED",
            "TestType": "Verification of repairs", "StartCasing": "100", "FinalCasing": "97",
            "Initial Tubing": "0", "LossGain": "-3",
        })
        self.insert("raw_mit", "mit", 3, {
            "ApiCountyCode": "bad", "ApiSequenceNumber": "6072", "DocumentNumber": "124",
            "TestDate": "not a date", "ReceiveDate": "", "FormStatus": "Failed",
            "StartCasing": "not measured", "LossGain": "NaN",
        })
        common = {"ApiCountyCode": "1", "ApiSequenceNumber": "6072", "FacilityId": "31",
                  "ApiSidetrack": "00", "FormationCode": "X", "ReportYear": "2020", "ReportMonth": "1",
                  "WellStatus": "SI", "DaysProduced": "0", "OilProduced": "12.5", "GasPressureCasing": "0"}
        self.insert("raw_production_reports", "prod_a", 2, {**common, "DocNum": "20", "AcceptedDate": "02/10/2020 12:30:00"})
        self.insert("raw_production_reports", "prod_a", 3, {**common, "DocNum": "21", "AcceptedDate": "03/10/2020 12:30:00", "Revised": "Y", "OilProduced": "15"})
        self.insert("raw_production_reports", "prod_b", 2, {**common, "DocNum": "22", "AcceptedDate": "12/31/2019 12:30:00"})
        self.insert("raw_production_reports", "prod_b", 3, {**common, "ApiCountyCode": "unknown", "DocNum": "23", "ReportMonth": "13", "AcceptedDate": "bad", "WaterProduced": "not measured"})

    def test_row_grain_dates_flags_and_lineage_are_preserved(self):
        self.seed()
        counts = harmonize_measurements(self.conn)
        self.assertEqual(counts["harm_mit_tests"], 2)
        self.assertEqual(counts["harm_production_reports"], 4)
        self.assertEqual(counts["harm_production_duplicate_keys"], 1)
        self.assertEqual(counts["harm_production_overlapping_sources"], 1)
        mit = self.conn.execute("""SELECT api10,test_date,well_status_during_test_raw,
                form_approval_status_raw,start_casing,final_casing,loss_gain,pressure_unit
                FROM harm_mit_tests WHERE raw_row_number=2""").fetchone()
        self.assertEqual(mit, ("0500106072", "2020-01-01", "SI", "APPROVED", 100, 97, -3, None))
        invalid_mit = self.conn.execute("SELECT api10,test_date,start_casing,loss_gain,quality_flags FROM harm_mit_tests WHERE raw_row_number=3").fetchone()
        self.assertEqual(invalid_mit[:4], (None, None, None, None))
        self.assertIn("invalid_or_missing_api", invalid_mit[4])
        self.assertIn("invalid_test_date", invalid_mit[4])
        self.assertIn("invalid_start_casing", invalid_mit[4])
        period = self.conn.execute("SELECT report_period,accepted_at,oil_produced,version_resolution FROM harm_production_reports WHERE source_id='prod_a' AND raw_row_number=3").fetchone()
        self.assertEqual(period, ("2020-01", "2020-03-10T12:30:00", 15, "unresolved"))
        bad = self.conn.execute("SELECT api10,report_month,report_period,accepted_at,water_produced,quality_flags FROM harm_production_reports WHERE source_id='prod_b' AND raw_row_number=3").fetchone()
        self.assertEqual(bad[:5], (None, None, None, None, None))
        self.assertIn("invalid_or_missing_report_month", bad[5])
        early = self.conn.execute("SELECT quality_flags FROM harm_production_reports WHERE source_id='prod_b' AND raw_row_number=2").fetchone()[0]
        self.assertIn("acceptance_precedes_report_month", early)
        self.assertFalse(self.conn.execute("PRAGMA foreign_key_check").fetchall())
        self.assertEqual(harmonize_measurements(self.conn), counts)

    def test_savepoint_preserves_caller_transaction(self):
        self.seed()
        self.conn.execute("SAVEPOINT caller")
        harmonize_measurements(self.conn)
        self.conn.execute("ROLLBACK TO caller")
        self.conn.execute("RELEASE caller")
        self.assertIsNone(self.conn.execute("SELECT name FROM sqlite_master WHERE name='harm_mit_tests'").fetchone())
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM raw_mit").fetchone()[0], 2)


if __name__ == "__main__":
    unittest.main()
