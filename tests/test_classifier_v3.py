"""The saved `latest_v3` model and the feature code must use the same 22 inputs."""
import json
import pickle
import unittest
from pathlib import Path

from scripts import features_v2 as fv
from scripts import features_v3 as f3

MODEL_DIR = Path(__file__).resolve().parent.parent / 'artifacts' / 'latest_v3'


class LatestV3Tests(unittest.TestCase):
    def test_contract_is_the_nineteen_inputs_plus_three(self):
        self.assertEqual(len(f3.FEATURES), 22)
        self.assertEqual(set(f3.FEATURES) - set(fv.FEATURES),
                         {'distance_to_nearest_place_km', 'distance_to_nearest_city_km', 'surface_ownership'})
        self.assertFalse(set(f3.FEATURES) & fv.FORBIDDEN)

    def test_saved_model_matches_the_feature_code(self):
        bundle = pickle.loads((MODEL_DIR / 'model.pkl').read_bytes())
        training = json.loads((MODEL_DIR / 'training.json').read_text())
        self.assertEqual(bundle['features'], f3.FEATURES)
        self.assertEqual(training['features'], f3.FEATURES)
        self.assertEqual(bundle['classifier'].n_features_in_, 22)


if __name__ == '__main__':
    unittest.main()
