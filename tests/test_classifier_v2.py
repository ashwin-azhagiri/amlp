"""Feature contract, label isolation and decision rule for the 19-input `latest_v2` classifier."""
import unittest

import numpy as np

from training import features_v2 as fv
from training.evaluate_holdout_v2 import decide, sign_test
from training.train_classifier_v2 import DECISION_RULE, candidate
from training.verify_features_v2 import close


def row(value=1.0, category='GAS', basin='Denver'):
    return {**dict.fromkeys(fv.NUMERIC, value), 'predominant_well_class': category, 'basin': basin}


def metrics(accuracy, macro_f1, high_correct, high_to_low):
    return {'accuracy': accuracy, 'macro_f1': macro_f1, 'high_to_low': high_to_low,
            'confusion_matrix': [[0, 0, 0], [0, 0, 0], [high_to_low, 0, high_correct]]}


class ContractTests(unittest.TestCase):
    def test_nineteen_ordered_inputs_extend_the_eight(self):
        self.assertEqual(len(fv.FEATURES), 19)
        self.assertEqual(len(set(fv.FEATURES)), 19)
        self.assertEqual(fv.NUMERIC[:7], fv.BASE_FEATURES[:7])
        self.assertEqual(fv.CATEGORICAL, ['predominant_well_class', 'basin'])
        self.assertEqual(set(fv.FEATURES) - set(fv.BASE_FEATURES), set(fv.DERIVED_DEFINITIONS))
        self.assertFalse(set(fv.FEATURES) & fv.FORBIDDEN)

    def test_matrix_ignores_labels_and_keeps_missing_values(self):
        item = row(None, None, None)
        item.update(priority_score=99, priority_rank='High', location_id='123')
        result = fv.matrix([item])
        self.assertEqual(result.shape, (1, 19))
        self.assertTrue(np.isnan(result[0, :17].astype(float)).all())
        self.assertEqual(list(result[0, 17:]), ['Unknown', 'Unknown'])

    def test_preprocessing_learns_from_training_rows_only(self):
        train = fv.matrix([row(1), row(3), row(None)])
        transform = fv.preprocessor().fit(train)
        medians = transform.named_transformers_['num'].statistics_.copy()
        np.testing.assert_allclose(medians, np.repeat(2., 17))
        transformed = transform.transform(fv.matrix([row(10000, 'NeverSeen', 'NeverSeen'), row(None, None, None)]))
        self.assertTrue(np.isfinite(transformed).all())
        np.testing.assert_equal(transform.named_transformers_['num'].statistics_, medians)
        width = len(transform.named_transformers_['cat'].get_feature_names_out())
        np.testing.assert_equal(transformed[:, -width:], 0)

    def test_load_rejects_unknown_label_role(self):
        with self.assertRaises(ValueError):
            fv.load('unused.sqlite', label_roles=['unranked'])

    def test_candidate_predicts_known_labels_with_missing_inputs(self):
        rng = np.random.default_rng(0)
        rows, labels = [], []
        for i in range(90):
            label = fv.LABELS[i % 3]
            item = row(float(i % 3) * 10 + rng.normal(), 'GAS' if i % 2 else 'OIL', 'Denver')
            if i % 7 == 0:
                item['median_vertical_depth'] = None
            rows.append(item)
            labels.append(label)
        model = candidate().fit(fv.matrix(rows), np.array(labels))
        self.assertEqual(sorted(model.classes_), sorted(fv.LABELS))
        self.assertGreater(np.mean(model.predict(fv.matrix(rows)) == np.array(labels)), 0.95)
        self.assertIn(model.predict(fv.matrix([row(None, None, None)]))[0], fv.LABELS)

    def test_value_comparison(self):
        self.assertTrue(close(None, None))
        self.assertFalse(close(None, 0))
        self.assertTrue(close(1 / 3, 0.3333333333333333))
        self.assertFalse(close('Denver', 'Piceance'))


class DecisionTests(unittest.TestCase):
    old = metrics(0.65, 0.645, 61, 6)

    def decision(self, new, checks=True, reproduced=True):
        return decide(DECISION_RULE, checks, reproduced, new, self.old)['use_latest_v2_for_demo']

    def test_switch_when_better_without_more_high_errors(self):
        self.assertTrue(self.decision(metrics(0.70, 0.70, 70, 5)))
        # A drop of two High sites and two more High-to-Low mistakes is within the stated tolerance.
        self.assertTrue(self.decision(metrics(0.70, 0.70, 59, 8)))

    def test_keep_baseline_when_evidence_is_mixed(self):
        self.assertFalse(self.decision(metrics(0.70, 0.64, 70, 5)))
        self.assertFalse(self.decision(metrics(0.65, 0.70, 70, 5)))
        self.assertFalse(self.decision(metrics(0.70, 0.70, 58, 6)))
        self.assertFalse(self.decision(metrics(0.70, 0.70, 70, 9)))
        self.assertFalse(self.decision(metrics(0.70, 0.70, 70, 5), checks=False))
        self.assertFalse(self.decision(metrics(0.70, 0.70, 70, 5), reproduced=False))

    def test_sign_test(self):
        self.assertEqual(sign_test(0, 0), 1.0)
        self.assertEqual(sign_test(5, 5), 1.0)
        self.assertAlmostEqual(sign_test(10, 0), 2 / 2 ** 10)
        self.assertAlmostEqual(sign_test(3, 9), sign_test(9, 3))


if __name__ == '__main__':
    unittest.main()
