"""Compare candidate site-context inputs against the 19-input classifier by cross-validation.

Development sites only. Held-out labels are never read.
Every configuration is scored on identical splits: the three stored folds, plus repeated
stratified three-fold splits with fixed seeds.
"""
import sys
import argparse
import json
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

if __package__:
    from .. import cross_validation as cv
    from .. import features_context as rv
    from ..train_classifier_v2 import BOOSTED
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import cross_validation as cv
    import features_context as rv
    from train_classifier_v2 import BOOSTED

NO_NEW_DATA = ['county_population', 'surface_ownership', 'inspection_equipment', 'action_recency']
TOWN = ['town_population', 'town_distance']
CONFIGURATIONS = {'reference_19_inputs': [], **{block: [block] for block in rv.BLOCKS},
                  'no_new_data_blocks': NO_NEW_DATA, 'town_blocks': TOWN, 'all_blocks': NO_NEW_DATA + TOWN}
KEEP_RULE, REPEAT_SEEDS, splits, summarise = cv.KEEP_RULE, cv.REPEAT_SEEDS, cv.splits, cv.summarise


def evaluate(rows, blocks, plan):
    numeric, categorical = rv.columns(blocks)
    y = np.array([r['priority_rank'] for r in rows])
    return cv.evaluate(rv.matrix(rows, numeric, categorical), y, numeric, categorical, plan), len(numeric) + len(categorical)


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
        reference = raw['reference_19_inputs']
        result[name] = {'blocks': blocks, 'inputs': inputs,
                        **{split: summarise(raw[name][split], None if name == 'reference_19_inputs' else reference[split]) for split in plan}}
        if name != 'reference_19_inputs':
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
