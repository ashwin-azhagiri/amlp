import sys
import unittest
from pathlib import Path

for _folder in ("data_build", "training", "webapp/server"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / _folder))
from harmonize_research_db import norm_api, norm_api10, norm_date, norm_datetime, norm_id, norm_number


class DatabaseNormalizerTests(unittest.TestCase):
    def test_identifiers_do_not_confuse_facilities_and_wells(self):
        self.assertEqual(norm_id("000319645.0"), "319645")
        self.assertIsNone(norm_id("unknown"))
        self.assertIsNone(norm_id("0"))
        self.assertEqual(norm_api("001", "06072"), "0500106072")
        self.assertEqual(norm_api("1.0", "6072.0"), "0500106072")
        self.assertEqual(norm_api10("05-001-06072-0000"), "0500106072")
        self.assertEqual(norm_api10("001-06072"), "0500106072")
        self.assertIsNone(norm_api10("0500000000"))
        self.assertIsNone(norm_api10("42-001-06072"))
        self.assertIsNone(norm_api10("319645"))

    def test_dates_preserve_time_and_reject_ambiguous_years(self):
        self.assertEqual(norm_date("20250701"), "2025-07-01")
        self.assertEqual(norm_date("45839"), "2025-07-01")
        self.assertEqual(norm_datetime("03/12/2020 13:24:14"), "2020-03-12T13:24:14")
        self.assertIsNone(norm_date("2025"))
        self.assertIsNone(norm_date("0"))
        self.assertIsNone(norm_date("02/30/2025"))
        self.assertIsNone(norm_number("<= 5 bbls"))
        self.assertIsNone(norm_number("NaN"))
        self.assertEqual(norm_number("-1.25"), -1.25)


if __name__ == "__main__":
    unittest.main()
