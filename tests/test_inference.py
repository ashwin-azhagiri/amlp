"""The inference entry point runs any saved model release. Skipped without a built database."""
import csv
import unittest
from pathlib import Path

from training import inference

DATABASE = Path('data/amlp.sqlite')


@unittest.skipUnless(DATABASE.exists(), 'application database not built')
class InferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = inference.load_model()

    def test_every_open_site_gets_a_category(self):
        rows = inference.predict(DATABASE, model=self.model)
        self.assertEqual(len(rows), 2263)
        self.assertEqual({r['model_version'] for r in rows}, {'latest_v3'})
        self.assertTrue(all(r['predicted_category'] in ('Low', 'Medium', 'High') for r in rows))
        self.assertTrue(all(abs(sum(r['class_probabilities_uncalibrated'].values()) - 1) < 1e-9 for r in rows))

    def test_earlier_release_matches_its_saved_held_out_predictions(self):
        earlier = inference.load_model('artifacts/archive/latest_v2')
        with open('artifacts/archive/latest_v2/holdout_predictions.csv') as file:
            saved = {r['location_id']: r['latest_v2_category'] for r in csv.DictReader(file)}
        rows = inference.predict(DATABASE, list(saved), earlier)
        self.assertEqual({r['model_version'] for r in rows}, {'latest_v2'})
        self.assertEqual({r['location_id']: r['predicted_category'] for r in rows}, saved)

    def test_ranked_unranked_and_unknown_sites(self):
        ranked, unranked = inference.predict(DATABASE, ['159818', '312749'], self.model)
        self.assertEqual([ranked['location_id'], unranked['location_id']], ['159818', '312749'])
        with self.assertRaises(KeyError):
            inference.predict(DATABASE, ['0'], self.model)


if __name__ == '__main__':
    unittest.main()
