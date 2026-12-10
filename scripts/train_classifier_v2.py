"""Reproduce the 19-input development result, then fit and save the `latest_v2` classifier.

Uses the 1,800 development sites only. The recipe and the holdout decision rule are written
to disk here, before `evaluate_holdout_v2.py` reads any held-out label.
"""
import argparse
import hashlib
import importlib.metadata
import json
import pickle
import platform
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.pipeline import Pipeline
from threadpoolctl import threadpool_limits

if __package__:
    from . import features_v2 as fv
    from .train_ml import category_metrics, matrix as base_matrix, preprocessor as base_preprocessor
else:
    import features_v2 as fv
    from train_ml import category_metrics, matrix as base_matrix, preprocessor as base_preprocessor

BOOSTED = dict(max_iter=150, max_leaf_nodes=15, learning_rate=.05, l2_regularization=1., early_stopping=False, random_state=42)
FOREST = dict(n_estimators=100, max_depth=10, min_samples_leaf=5, random_state=42, n_jobs=1)
# Fixed before the held-out sites are scored. "Sites" are counts among the 450 held-out sites.
DECISION_RULE = {
    'switch_requires': ['feature checks passed', 'development result reproduced',
                        'held-out accuracy above the baseline', 'held-out macro F1 above the baseline',
                        'no material deterioration in High-priority errors'],
    'material_deterioration': {'high_sites_correct_drop_more_than': 2, 'high_to_low_increase_more_than': 2},
    'otherwise': 'record the tradeoff and keep the saved eight-input forest as the demo default'}


def candidate():
    return Pipeline([('pre', fv.preprocessor()), ('model', HistGradientBoostingClassifier(**BOOSTED))])


def comparators():
    return {
        'boosted_19': (candidate, fv.matrix),
        'forest_19': (lambda: Pipeline([('pre', fv.preprocessor()), ('model', RandomForestClassifier(**FOREST))]), fv.matrix),
        'forest_8': (lambda: Pipeline([('preprocess', base_preprocessor(False)), ('model', RandomForestClassifier(**FOREST))]), base_matrix)}


def cross_validate(rows):
    y = np.array([r['priority_rank'] for r in rows])
    folds = np.array([r['cv_fold'] for r in rows])
    out = {}
    for name, (make, to_matrix) in comparators().items():
        X = to_matrix(rows)
        metrics = []
        for fold in range(3):
            train = folds != fold
            model = make().fit(X[train], y[train])
            metrics.append(category_metrics(y[~train], model.predict(X[~train])))
        out[name] = {'folds': metrics, **{key + '_mean': float(np.mean([m[key] for m in metrics])) for key in ['accuracy', 'macro_f1', 'high_recall']},
                     'high_to_low_total': int(sum(m['high_to_low'] for m in metrics))}
    return out


def run(database='data/amlp.sqlite', out='artifacts/archive/latest_v2', exploratory='artifacts/improvement_research/development_results.json'):
    out = Path(out)
    if (out / 'model.pkl').exists() or (out / 'training.json').exists():
        raise ValueError('A saved model exists; preserve it and use a new output directory.')
    contract = json.loads((out / 'feature_contract.json').read_text())
    if not contract['verified'] or contract['feature_order'] != fv.FEATURES:
        raise ValueError('Run verify_features_v2.py first')
    rows = fv.load(database, label_roles=['development'])
    digest = hashlib.sha256(json.dumps([[r['location_id']] + [r[k] for k in fv.FEATURES] for r in rows], sort_keys=True).encode()).hexdigest()
    if digest != contract['feature_values_sha256']:
        raise ValueError('Feature values changed since they were verified')
    dev = [r for r in rows if r['role'] == 'development']
    if len(dev) != 1800 or any(r['priority_rank'] is None for r in dev):
        raise ValueError('Expected 1800 labeled development sites')
    cv = cross_validate(dev)

    # Compare with the November exploratory run on the same folds.
    reference = {(e['features'], e['model']): e for e in json.loads(Path(exploratory).read_text())['experiments']}
    pairs = {'boosted_19': ('derived', 'boosted'), 'forest_19': ('derived', 'forest'), 'forest_8': ('baseline', 'forest')}
    reproduction = {}
    for name, key in pairs.items():
        reproduction[name] = {metric: {'now': cv[name][metric], 'november': reference[key][metric], 'difference': cv[name][metric] - reference[key][metric]}
                              for metric in ['accuracy_mean', 'macro_f1_mean', 'high_recall_mean']}
    reproduced = all(abs(v['difference']) < 1e-9 for item in reproduction.values() for v in item.values())
    improved = cv['boosted_19']['accuracy_mean'] > cv['forest_8']['accuracy_mean'] and cv['boosted_19']['macro_f1_mean'] > cv['forest_8']['macro_f1_mean']

    X, y = fv.matrix(dev), np.array([r['priority_rank'] for r in dev])
    model = candidate().fit(X, y)
    bundle = {'contract_version': fv.CONTRACT_VERSION, 'base_dataset': fv.BASE_DATASET, 'candidate_version': fv.CANDIDATE_VERSION,
              'source_snapshot': fv.SNAPSHOT, 'features': fv.FEATURES, 'numeric': fv.NUMERIC, 'categorical': fv.CATEGORICAL,
              'label_order': fv.LABELS, 'classifier': model}
    data = pickle.dumps(bundle)
    reloaded = pickle.loads(data)
    training_predictions = model.predict(X)
    assert np.array_equal(training_predictions, reloaded['classifier'].predict(X))
    assert np.allclose(model.predict_proba(X), reloaded['classifier'].predict_proba(X))
    # Refit from scratch to confirm the saved model is deterministic.
    assert np.array_equal(training_predictions, candidate().fit(X, y).predict(X))

    training = {
        'contract_version': fv.CONTRACT_VERSION, 'scope': 'Development sites only. No held-out label was read.',
        'development_sites': len(dev), 'feature_values_sha256': digest,
        'recipe': {'estimator': 'sklearn.ensemble.HistGradientBoostingClassifier', 'parameters': BOOSTED,
                   'preprocessing': 'median imputation with missing indicators for numeric inputs; one-hot categories with unseen values ignored; fit on training rows only',
                   'class_weights': None, 'tuning': 'none; settings fixed by the November exploratory run', 'fit_on': 'all 1,800 development sites'},
        'comparator_parameters': {'forest': FOREST},
        'cross_validation': cv, 'reproduction_of_november_run': reproduction, 'development_result_reproduced': reproduced,
        'development_improvement_over_eight_input_forest': improved,
        'training_fit': category_metrics(y, training_predictions),
        'classes': model.classes_.tolist(),
        'decision_rule': DECISION_RULE,
        'artifact_sha256': hashlib.sha256(data).hexdigest(),
        'runtime': {'python': platform.python_version(), **{k: importlib.metadata.version(k) for k in ['numpy', 'scikit-learn']}}}
    (out / 'model.pkl').write_bytes(data)
    (out / 'training.json').write_text(json.dumps(training, indent=2, allow_nan=False) + '\n')
    return training


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', default='data/amlp.sqlite')
    p.add_argument('--output-dir', default='artifacts/archive/latest_v2')
    a = p.parse_args()
    with threadpool_limits(limits=1):
        result = run(a.database, a.output_dir)
    for name, item in result['cross_validation'].items():
        print(f"{name}: accuracy={item['accuracy_mean']:.4f} macro_f1={item['macro_f1_mean']:.4f} high_recall={item['high_recall_mean']:.4f} high_to_low={item['high_to_low_total']}")
    print('reproduced November run:', result['development_result_reproduced'])
    print('artifact sha256:', result['artifact_sha256'])
