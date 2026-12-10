"""Location, ownership and equipment candidates (`research_v2`)."""
import unittest

import numpy as np

from scripts import features_research_v2 as rv
from scripts import features_v2 as fv


class ResearchV2Tests(unittest.TestCase):
    def test_site_point_takes_highest_latitude_then_longitude(self):
        self.assertEqual(rv.site_point({(40.0, -104.0), (40.5, -105.0)}), (40.5, -105.0))
        self.assertEqual(rv.site_point({(40.5, -105.0), (40.5, -104.0)}), (40.5, -104.0))
        self.assertIsNone(rv.site_point(set()))

    def test_distance_matches_known_length(self):
        # One degree of latitude is about 111.195 km on the mean-radius sphere.
        d = rv.distances_km([(39.0, -105.0)], [(40.0, -105.0), (39.0, -105.0)])
        self.assertAlmostEqual(d[0, 0], 111.195, places=2)
        self.assertAlmostEqual(d[0, 1], 0.0, places=9)

    def test_population_potential_halves_at_the_half_weight_distance(self):
        one_degree_km = rv.distances_km([(39.0, -105.0)], [(40.0, -105.0)])[0, 0]
        site = (39.0, -105.0)
        north = lambda km: (39.0 + km / one_degree_km, -105.0)
        places = [{'population': 20000, 'latitude': north(5)[0], 'longitude': -105.0},
                  {'population': 8000, 'latitude': north(20)[0], 'longitude': -105.0},
                  {'population': 0, 'latitude': 39.0, 'longitude': -105.0}]
        result = rv.town_features([site], places)
        self.assertAlmostEqual(result['town_population_potential_h5km'][0], 20000 / 2 + 8000 / 16, delta=1)
        self.assertAlmostEqual(result['town_population_potential_h20km'][0], 20000 * 2 ** -0.25 + 8000 / 2, delta=1)
        # Places with no residents are ignored, so the empty place at the site is not the nearest.
        self.assertAlmostEqual(result['distance_to_nearest_place_km'][0], 5, places=3)
        self.assertAlmostEqual(result['distance_to_nearest_city_km'][0], 5, places=3)

    def test_tank_battery_normalisation(self):
        self.assertEqual(rv.tank_battery(['Same as Well (on-site)', '']), 'on_site')
        self.assertEqual(rv.tank_battery(['Site ID 324634 (off-site)']), 'off_site')
        self.assertEqual(rv.tank_battery(['Same as Well (non-contiguous site)']), 'non_contiguous')
        self.assertEqual(rv.tank_battery(['None', None]), 'none')
        self.assertEqual(rv.tank_battery(['None', 'Same as Well (on-site)']), 'mixed')
        self.assertIsNone(rv.tank_battery(['', None]))

    def test_blocks_extend_the_nineteen_inputs_without_forbidden_fields(self):
        numeric, categorical = rv.columns(list(rv.BLOCKS))
        self.assertEqual(numeric[:len(fv.NUMERIC)], fv.NUMERIC)
        self.assertEqual(categorical[:2], fv.CATEGORICAL)
        self.assertEqual(len(numeric) + len(categorical), 19 + len(rv.FEATURES))
        self.assertEqual(len(set(numeric + categorical)), len(numeric + categorical))
        self.assertFalse(set(rv.FEATURES) & fv.FORBIDDEN)
        self.assertEqual(set(rv.FEATURES), set(rv.DEFINITIONS))
        self.assertNotIn('tank_battery', rv.columns([b for b in rv.BLOCKS if b not in rv.DIAGNOSTIC_BLOCKS])[1])

    def test_matrix_keeps_missing_values(self):
        numeric, categorical = rv.columns(['F4_surface_ownership', 'F10_action_recency'])
        row = {**dict.fromkeys(numeric), **dict.fromkeys(categorical), 'priority_rank': 'High'}
        result = rv.matrix([row], numeric, categorical)
        self.assertEqual(result.shape, (1, 21))
        self.assertTrue(np.isnan(result[0, :len(numeric)].astype(float)).all())
        self.assertEqual(list(result[0, len(numeric):]), ['Unknown'] * 3)


if __name__ == '__main__':
    unittest.main()
