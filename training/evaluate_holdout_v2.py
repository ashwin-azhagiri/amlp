"""Score the saved `latest_v2` classifier and the saved eight-input forest on the same 450 held-out sites.

Runs once. The recipe and decision rule come from `training.json`, written before this script
reads a held-out label. These 450 sites were already used to report the Midterm forest, so this
is a comparison on a reused holdout, not a fresh test.
"""
import argparse
import csv
import hashlib
import json
import pickle
from math import comb
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

if __package__:
    from . import features_v2 as fv
    from .train_ml import FEATURES as BASE_FEATURES, category_metrics, matrix as base_matrix
else:
    import features_v2 as fv
    from train_ml import FEATURES as BASE_FEATURES, category_metrics, matrix as base_matrix


def load_pickle(path, expected_sha256):
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError(f'Artifact checksum mismatch: {path}')
    # Only trusted, locally produced artifacts are loaded.
    return pickle.loads(data)


def sign_test(only_a, only_b):
    """Two-sided exact test on the sites where exactly one model is right."""
    n = only_a + only_b
    if n == 0:
        return 1.0
    tail = sum(comb(n, k) for k in range(0, min(only_a, only_b) + 1)) / 2 ** n
    return float(min(1.0, 2 * tail))


def decide(rule, checks_passed, reproduced, new, old):
    limits = rule['material_deterioration']
    high_correct = lambda m: m['confusion_matrix'][2][2]
    reasons = {
        'feature checks passed': bool(checks_passed),
        'development result reproduced': bool(reproduced),
        'held-out accuracy above the baseline': new['accuracy'] > old['accuracy'],
        'held-out macro F1 above the baseline': new['macro_f1'] > old['macro_f1'],
        'no material deterioration in High-priority errors':
            high_correct(old) - high_correct(new) <= limits['high_sites_correct_drop_more_than']
            and new['high_to_low'] - old['high_to_low'] <= limits['high_to_low_increase_more_than']}
    assert list(reasons) == rule['switch_requires']
    return {'conditions': reasons, 'use_latest_v2_for_demo': all(reasons.values())}


def run(database='data/amlp.sqlite', new_dir='artifacts/archive/latest_v2', old_dir='artifacts/latest_v1'):
    new_dir, old_dir = Path(new_dir), Path(old_dir)
    target = new_dir / 'holdout_comparison.json'
    if target.exists():
        raise ValueError('The held-out comparison has already been run; it is not repeated.')
    training = json.loads((new_dir / 'training.json').read_text())
    contract = json.loads((new_dir / 'feature_contract.json').read_text())
    old_results = json.loads((old_dir / 'results.json').read_text())
    new_bundle = load_pickle(new_dir / 'model.pkl', training['artifact_sha256'])
    old_bundle = load_pickle(old_dir / 'bundle.pkl', old_results['artifact_sha256'])
    if new_bundle['features'] != fv.FEATURES or old_bundle['features'] != BASE_FEATURES:
        raise ValueError('Unsupported feature contract')

    rows = [r for r in fv.load(database, label_roles=['test']) if r['role'] == 'test']
    if len(rows) != 450 or any(r['priority_rank'] is None for r in rows):
        raise ValueError('Expected 450 labeled held-out sites')
    y = np.array([r['priority_rank'] for r in rows])
    new_pred = new_bundle['classifier'].predict(fv.matrix(rows))
    old_pred = old_bundle['classifier'].predict(base_matrix(rows))
    new_prob = new_bundle['classifier'].predict_proba(fv.matrix(rows))

    # The saved forest must reproduce its own Midterm predictions on these sites.
    with (old_dir / 'test_predictions.csv').open() as file:
        midterm = {r['location_id']: r['predicted_category'] for r in csv.DictReader(file)}
    baseline_reproduced = all(midterm[r['location_id']] == p for r, p in zip(rows, old_pred))
    new, old = category_metrics(y, new_pred), category_metrics(y, old_pred)
    baseline_reproduced = baseline_reproduced and old['confusion_matrix'] == old_results['test']['classifier']['confusion_matrix']
    if not baseline_reproduced:
        raise ValueError('The saved forest does not reproduce its Midterm held-out predictions')

    new_right, old_right = new_pred == y, old_pred == y
    paired = {'both_right': int(np.sum(new_right & old_right)), 'only_latest_v2_right': int(np.sum(new_right & ~old_right)),
              'only_forest_right': int(np.sum(~new_right & old_right)), 'both_wrong': int(np.sum(~new_right & ~old_right))}
    paired['sign_test_p_value'] = sign_test(paired['only_latest_v2_right'], paired['only_forest_right'])

    subgroups = {}
    masks = {'wells_remaining': np.array([r['remaining_wells'] is not None and r['remaining_wells'] > 0 for r in rows]),
             'zero_remaining': np.array([r['remaining_wells'] == 0 for r in rows])}
    for name, mask in masks.items():
        subgroups[name] = {'n': int(mask.sum()), 'classes': {c: int(np.sum(y[mask] == c)) for c in fv.LABELS},
                           'latest_v2': category_metrics(y[mask], new_pred[mask]), 'forest_8': category_metrics(y[mask], old_pred[mask])}

    qa = json.loads((new_dir / 'feature_qa.json').read_text())
    decision = decide(training['decision_rule'], contract['verified'] and not qa['failures'], training['development_result_reproduced']
                      and training['development_improvement_over_eight_input_forest'], new, old)
    result = {
        'scope': 'One comparison on the 450 held-out sites. They were already used to report the Midterm forest, so this is a reused holdout.',
        'sites': len(rows), 'classes': {c: int(np.sum(y == c)) for c in fv.LABELS},
        'models': {'latest_v2': {'artifact_sha256': training['artifact_sha256'], 'inputs': 19, 'estimator': training['recipe']['estimator']},
                   'forest_8': {'artifact_sha256': old_results['artifact_sha256'], 'inputs': 8, 'estimator': 'sklearn.ensemble.RandomForestClassifier'}},
        'label_order': fv.LABELS, 'latest_v2': new, 'forest_8': old, 'forest_8_reproduces_midterm_predictions': baseline_reproduced,
        'difference': {'accuracy': new['accuracy'] - old['accuracy'], 'macro_f1': new['macro_f1'] - old['macro_f1'],
                       'high_recall': new['high_recall'] - old['high_recall'], 'high_to_low': new['high_to_low'] - old['high_to_low']},
        'paired': paired, 'subgroups': subgroups,
        'development_cross_validation_accuracy': {k: training['cross_validation'][k]['accuracy_mean'] for k in ['boosted_19', 'forest_8']},
        'goal_75_percent_accuracy_met': new['accuracy'] >= 0.75,
        'decision_rule': training['decision_rule'], 'decision': decision}
    with (new_dir / 'holdout_predictions.csv').open('w', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(['location_id', 'official_category', 'latest_v2_category', 'forest_8_category'] + ['latest_v2_probability_' + c for c in new_bundle['classifier'].classes_])
        for r, a, b, p in zip(rows, new_pred, old_pred, new_prob):
            writer.writerow([r['location_id'], r['priority_rank'], a, b] + [f'{v:.6f}' for v in p])
    target.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', default='data/amlp.sqlite')
    a = p.parse_args()
    with threadpool_limits(limits=1):
        result = run(a.database)
    for name in ['latest_v2', 'forest_8']:
        m = result[name]
        print(f"{name}: accuracy={m['accuracy']:.4f} macro_f1={m['macro_f1']:.4f} high_recall={m['high_recall']:.4f} high_to_low={m['high_to_low']}")
    print(json.dumps(result['decision'], indent=2))
