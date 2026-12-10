"""Training-fold isolation and metric contracts for the ML experiment."""
import unittest
import numpy as np
from training.train_ml import FEATURES, category_metrics, matrix, preprocessor, score_metrics


def row(value, category='Gas'):
    return {**dict.fromkeys(FEATURES[:-1], value), FEATURES[-1]: category}


class PipelineTests(unittest.TestCase):
    def test_matrix_missing_and_input_whitelist(self):
        original = row(None, None)
        original['priority_score'] = 99  # Labels must never enter the design matrix.
        original['location_id'] = '123'
        result = matrix([original])
        self.assertEqual(result.shape, (1, 8))
        self.assertTrue(np.isnan(result[0, :7].astype(float)).all())
        self.assertEqual(result[0, 7], 'Unknown')
        self.assertIsNone(original['remaining_wells'])

    def test_training_only_median_scaling_and_unseen_category(self):
        train = matrix([row(1), row(3), row(None)])
        held_out = matrix([row(10000, 'PreviouslyUnseen'), row(None, None)])
        transform = preprocessor(True).fit(train)
        numeric = transform.named_transformers_['numeric']
        np.testing.assert_allclose(numeric['impute'].statistics_, np.repeat(2., 7))
        # Imputation occurs before standardization, all fitted on training rows.
        np.testing.assert_allclose(numeric['scale'].mean_[:7], np.repeat(2., 7))
        before_medians = numeric['impute'].statistics_.copy()
        before_means = numeric['scale'].mean_.copy()
        transformed = transform.transform(held_out)
        self.assertTrue(np.isfinite(transformed).all())
        self.assertGreater(transformed[0, 0], 1000)
        np.testing.assert_equal(numeric['impute'].statistics_, before_medians)
        np.testing.assert_equal(numeric['scale'].mean_, before_means)
        # Both held-out category names are absent from the learned one-hot vocabulary.
        width = len(transform.named_transformers_['class'].get_feature_names_out())
        np.testing.assert_equal(transformed[:, -width:], 0)

    def test_all_numeric_missing_training_and_prediction(self):
        for scale in [False, True]:
            transform = preprocessor(scale).fit(matrix([row(None, None), row(None, 'Gas')]))
            prediction_input = transform.transform(matrix([row(None, 'NewClass')]))
            self.assertTrue(np.isfinite(prediction_input).all())
            self.assertGreaterEqual(prediction_input.shape[1], 7)

    def test_category_metrics_order_and_severe_errors(self):
        result = category_metrics(np.array(['Low','Medium','High','High']),
                                  np.array(['Low','High','Low','High']))
        self.assertEqual(result['confusion_matrix'], [[1,0,0],[0,0,1],[1,0,1]])
        self.assertEqual(result['high_to_low'], 1)
        self.assertEqual(result['high_recall'], .5)
        self.assertEqual(result['accuracy'], .5)
        self.assertAlmostEqual(result['macro_f1'], (2/3 + 0 + .5)/3)
        absent = category_metrics(np.array(['Low']), np.array(['Low']))
        self.assertEqual(absent['high_recall'], 0)
        self.assertEqual(absent['macro_f1'], 1/3)

    def test_score_metrics_in_score_points(self):
        metrics = score_metrics(np.array([10., 60., 100.]), np.array([13., 56., 100.]))
        self.assertAlmostEqual(metrics['mae'], 7/3)
        self.assertAlmostEqual(metrics['rmse'], np.sqrt(25/3))


if __name__ == '__main__':
    unittest.main()
