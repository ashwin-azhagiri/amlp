"""Model-family comparison on the 19-input and 22-input sets: model list, score cut-offs and preprocessing."""
import unittest

import numpy as np

from training.research import compare_methods_round2 as r2
from training import features_v2 as fv


class FixedScores:
    def __init__(self, scores):
        self.scores = np.array(scores, dtype=float)

    def predict(self, X):
        return self.scores


class Round2Tests(unittest.TestCase):
    def test_model_list_and_input_sets(self):
        self.assertEqual(len(r2.MODELS), 11)
        self.assertIn(r2.REFERENCE, r2.MODELS)
        self.assertEqual([len(n) + len(c) for n, c in r2.INPUT_SETS.values()], [19, 22])
        self.assertEqual([name for name, (target, _, _) in r2.MODELS.items() if target == 'score'], ['R2_boosted_score_regressor'])
        for numeric, categorical in r2.INPUT_SETS.values():
            self.assertFalse(set(numeric + categorical) & fv.FORBIDDEN)

    def test_score_predictions_are_cut_at_the_official_thresholds(self):
        predicted, scores = r2.predict_categories('score', FixedScores([-3, 44.99, 45, 64.99, 65, 140]), None)
        self.assertEqual(list(predicted), ['Low', 'Low', 'Medium', 'Medium', 'High', 'High'])
        self.assertEqual((scores.min(), scores.max()), (0.0, 100.0))

    def test_scaled_preprocessing_standardizes_and_tree_preprocessing_does_not(self):
        X = np.array([[1.0, 'a'], [3.0, 'b'], [np.nan, 'a']], dtype=object)
        tree = r2.preprocessor('tree', ['x'], ['c']).fit_transform(X)
        scaled = r2.preprocessor('scaled', ['x'], ['c']).fit_transform(X)
        self.assertEqual(tree.shape, (3, 4))  # value, missing flag, two categories
        np.testing.assert_allclose(tree[:, 0], [1, 3, 2])
        np.testing.assert_allclose(scaled[:, 0].mean(), 0, atol=1e-12)
        self.assertTrue(np.isfinite(scaled).all())

    def test_every_model_builds(self):
        for name, (target, kind, make) in r2.MODELS.items():
            self.assertIn(target, ('classifier', 'score'), name)
            self.assertIn(kind, ('tree', 'scaled'), name)
            self.assertTrue(hasattr(make(), 'fit'), name)


if __name__ == '__main__':
    unittest.main()
