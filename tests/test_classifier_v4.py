"""The saved `latest_v4` model and the feature code must use the same 23 inputs."""
import json
import pickle
import unittest
from pathlib import Path

from scripts import features_v2 as fv
from scripts import features_v3 as f3
from scripts import features_v4 as f4

MODEL_DIR = Path(__file__).resolve().parent.parent / 'artifacts' / 'latest_v4'


class LatestV4Tests(unittest.TestCase):
    def test_contract_is_the_twenty_two_inputs_plus_years_on_list(self):
        self.assertEqual(len(f4.FEATURES), 23)
        self.assertEqual(set(f4.FEATURES) - set(f3.FEATURES), {'years_on_official_list'})
        self.assertFalse(set(f4.FEATURES) & fv.FORBIDDEN)

    def test_saved_model_matches_the_feature_code(self):
        bundle = pickle.loads((MODEL_DIR / 'model.pkl').read_bytes())
        training = json.loads((MODEL_DIR / 'training.json').read_text())
        self.assertEqual(bundle['features'], f4.FEATURES)
        self.assertEqual(training['features'], f4.FEATURES)
        self.assertEqual(bundle['classifier'].n_features_in_, 23)


if __name__ == '__main__':
    unittest.main()
