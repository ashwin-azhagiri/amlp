"""Compare the `research_v2` candidate blocks with the 19-input `latest_v2` recipe on development sites.

Development sites only. The 450 held-out sites and December data are never read.
Every configuration is scored on identical splits: the three stored folds, plus repeated
stratified three-fold splits with fixed seeds.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from threadpoolctl import threadpool_limits

if __package__:
    from . import features_research_v2 as rv
    from .train_classifier_v2 import BOOSTED
    from .train_ml import category_metrics
else:
    import features_research_v2 as rv
    from train_classifier_v2 import BOOSTED
    from train_ml import category_metrics

# Fixed before any result is seen.
REPEAT_SEEDS = list(range(10))
NO_NEW_DATA = ['F3_county_population', 'F4_surface_ownership', 'F7_equipment', 'F10_action_recency']
TOWN = ['F1_town_population', 'F2_town_distance']
CONFIGURATIONS = {'latest_v2_19_inputs': [], **{block: [block] for block in rv.BLOCKS},
                  'no_new_data_blocks': NO_NEW_DATA, 'town_blocks': TOWN, 'all_blocks': NO_NEW_DATA + TOWN}
KEEP_RULE = {'measure': 'mean paired difference from latest_v2_19_inputs over the repeated splits',
             'keep_when': {'accuracy_gain_at_least': 0.005, 'macro_f1_not_lower': True, 'high_recall_drop_at_most': 0.01}}
METRICS = ['accuracy', 'macro_f1', 'high_recall', 'high_to_low']


def model(numeric, categorical):
    pre = ColumnTransformer([
        ('num', SimpleImputer(strategy='median', add_indicator=True, keep_empty_features=True), list(range(len(numeric)))),
        ('cat', OneHotEncoder(handle_unknown='ignore', sparse_output=False), list(range(len(numeric), len(numeric) + len(categorical))))])
    return Pipeline([('pre', pre), ('model', HistGradientBoostingClassifier(**BOOSTED))])


def splits(y, stored_folds):
    """Named lists of (train, validation) index pairs shared by every configuration."""
    stored = [(np.where(stored_folds != f)[0], np.where(stored_folds == f)[0]) for f in range(3)]
    repeated = []
    for seed in REPEAT_SEEDS:
        repeated.extend(StratifiedKFold(n_splits=3, shuffle=True, random_state=seed).split(np.zeros(len(y)), y))
    return {'stored_folds': stored, 'repeated': repeated}


def evaluate(rows, blocks, plan):
    numeric, categorical = rv.columns(blocks)
    X = rv.matrix(rows, numeric, categorical)
    y = np.array([r['priority_rank'] for r in rows])
    out = {}
    for name, pairs in plan.items():
        per_split = []
        for train, validation in pairs:
            fitted = model(numeric, categorical).fit(X[train], y[train])
            m = category_metrics(y[validation], fitted.predict(X[validation]))
            per_split.append({k: m[k] for k in METRICS})
        out[name] = per_split
    return out, len(numeric) + len(categorical)


def summarise(per_split, reference=None):
    summary = {k: float(np.mean([s[k] for s in per_split])) for k in METRICS}
    if reference is not None:
        for k in METRICS:
            difference = np.array([s[k] for s in per_split]) - np.array([s[k] for s in reference])
            summary[k + '_difference'] = float(difference.mean())
            summary[k + '_difference_std'] = float(difference.std(ddof=1))
        summary['splits_better_on_accuracy'] = int(np.sum(np.array([s['accuracy'] for s in per_split]) > np.array([s['accuracy'] for s in reference])))
    return summary


def run(database='data/amlp.sqlite', out='artifacts/feature_research_v2'):
    out = Path(out)
    target = out / 'development_comparison.json'
    if target.exists():
        raise ValueError('Comparison already saved; preserve it and use a new output directory.')
    rv.ensure(database)
    rows = [r for r in rv.load(database, label_roles=['development']) if r['role'] == 'development']
    if len(rows) != 1800:
        raise ValueError('Expected 1800 development sites')
    y = np.array([r['priority_rank'] for r in rows])
    plan = splits(y, np.array([r['cv_fold'] for r in rows]))
    raw, result = {}, {}
    for name, blocks in CONFIGURATIONS.items():
        raw[name], inputs = evaluate(rows, blocks, plan)
        reference = raw['latest_v2_19_inputs']
        result[name] = {'blocks': blocks, 'inputs': inputs,
                        **{split: summarise(raw[name][split], None if name == 'latest_v2_19_inputs' else reference[split]) for split in plan}}
        if name != 'latest_v2_19_inputs':
            d = result[name]['repeated']
            rule = KEEP_RULE['keep_when']
            result[name]['diagnostic_only'] = any(b in rv.DIAGNOSTIC_BLOCKS for b in blocks)
            result[name]['meets_keep_rule'] = not result[name]['diagnostic_only'] and bool(d['accuracy_difference'] >= rule['accuracy_gain_at_least'] and d['macro_f1_difference'] >= 0
                                                   and d['high_recall_difference'] >= -rule['high_recall_drop_at_most'])
        print(f"{name:28s} inputs={inputs:2d} stored acc={result[name]['stored_folds']['accuracy']:.4f} "
              f"repeated acc={result[name]['repeated']['accuracy']:.4f} f1={result[name]['repeated']['macro_f1']:.4f} "
              f"high_recall={result[name]['repeated']['high_recall']:.4f}", flush=True)
    document = {'scope': 'Development cross-validation only. No held-out or December label was read.', 'development_sites': len(rows),
                'recipe': {'estimator': 'sklearn.ensemble.HistGradientBoostingClassifier', 'parameters': BOOSTED},
                'splits': {'stored_folds': 3, 'repeated': f'{len(REPEAT_SEEDS)} repeats of stratified 3-fold, seeds {REPEAT_SEEDS}'},
                'keep_rule': KEEP_RULE, 'feature_definitions': rv.DEFINITIONS, 'configurations': result,
                'coverage': {k: sum(r[k] is not None for r in rows) for k in rv.FEATURES}}
    out.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, indent=2, allow_nan=False) + '\n')
    return document


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', default='data/amlp.sqlite')
    p.add_argument('--output-dir', default='artifacts/feature_research_v2')
    a = p.parse_args()
    with threadpool_limits(limits=1):
        run(a.database, a.output_dir)
