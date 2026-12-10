"""Inspection-finding candidates (`research_v3`)."""
import unittest
from datetime import date

from scripts import compare_research_v3 as round3
from scripts import features_research_v3 as r3
from scripts import features_v2 as fv

CUTOFF = date(2026, 11, 8)


class FindingTests(unittest.TestCase):
    def test_counts_distinct_inspections_with_adverse_items(self):
        findings = [('stormwaters', 'A', 'U', 'P', '2024-01-01'), ('stormwaters', 'A', 'U', 'I', '2024-01-01'),
                    ('stormwaters', 'B', None, 'F', '2025-01-01'), ('pits', 'B', 'V', None, '2026-11-01'),
                    ('locations', 'C', 'U', None, '2020-06-01')]
        values = r3.summarise(10, findings, CUTOFF)
        self.assertEqual(values['adverse_stormwater_documents'], 1)
        self.assertEqual(values['adverse_pit_documents'], 1)
        self.assertEqual(values['adverse_location_documents'], 1)
        self.assertEqual(values['adverse_tank_berm_documents'], 0)
        self.assertEqual(values['adverse_documents'], 3)
        self.assertEqual(values['violation_documents'], 1)
        self.assertEqual(values['stormwater_control_inadequate_documents'], 2)
        self.assertAlmostEqual(values['adverse_document_share'], 0.3)
        self.assertEqual(values['days_since_last_adverse_finding'], 7)

    def test_history_without_findings_is_zero_not_missing(self):
        values = r3.summarise(4, [], CUTOFF)
        self.assertEqual(values['adverse_documents'], 0)
        self.assertEqual(values['adverse_document_share'], 0)
        self.assertIsNone(values['days_since_last_adverse_finding'])
        self.assertEqual(set(values), set(r3.FINDING_FEATURES))

    def test_community_lookup_and_area(self):
        square = {'type': 'Polygon', 'coordinates': [[[-105.0, 40.0], [-104.9, 40.0], [-104.9, 40.1], [-105.0, 40.1], [-105.0, 40.0]]]}
        area = r3.polygon_area_km2(square)
        self.assertAlmostEqual(area, 0.1 * 0.1 * 111.32 ** 2 * 0.7654, delta=1.0)
        group = {'geoid': '080010001001', 'di_flag_count': 2, 'enviroscreen_percentile': 71.5, 'population': 950,
                 'floodplain_percent': 3.0, 'impaired_streams_index': 40.0, 'geometry': square}
        prepared = r3.prepare_groups([group])
        inside = r3.community_values((40.05, -104.95), prepared)
        self.assertEqual(inside['di_flag_count'], 2)
        self.assertAlmostEqual(inside['block_group_population_density'], 950 / area)
        outside = r3.community_values((41.0, -104.95), prepared)
        self.assertTrue(all(v is None for v in outside.values()))
        self.assertTrue(all(v is None for v in r3.community_values(None, prepared).values()))

    def test_years_on_list_uses_the_earliest_held_list(self):
        self.assertEqual(r3.years_on_list([2025, 2019, 2021]), 7)
        self.assertEqual(r3.years_on_list([2025]), 1)
        self.assertEqual(r3.years_on_list([]), 0)

    def test_blocks_and_configurations(self):
        self.assertEqual(len(r3.FEATURES), 16)
        self.assertEqual(set(r3.FEATURES), set(r3.DEFINITIONS))
        self.assertFalse(set(r3.FEATURES) & fv.FORBIDDEN)
        self.assertEqual(round3.CONFIGURATIONS[round3.REFERENCE], [])
        for blocks in round3.CONFIGURATIONS.values():
            self.assertTrue(set(blocks) <= set(r3.BLOCKS))


if __name__ == '__main__':
    unittest.main()
