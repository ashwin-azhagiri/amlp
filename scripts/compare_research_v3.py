"""Round 3: compare inspection findings and community context with the 22-input `latest_v3` recipe.

Development sites only. The 450 held-out sites and December data are never read.
Same recipe and same splits as rounds 1 and 2.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

if __package__:
    from . import compare_research_v2 as round1
    from . import features_research_v2 as rv
    from . import features_research_v3 as r3
    from . import features_v3 as f3
    from .train_classifier_v2 import BOOSTED
    from .train_ml import category_metrics
else:
    import compare_research_v2 as round1
    import features_research_v2 as rv
    import features_research_v3 as r3
    import features_v3 as f3
    from train_classifier_v2 import BOOSTED
    from train_ml import category_metrics

REFERENCE = 'latest_v3_22_inputs'
# Fixed before any result is seen.
FINDINGS = ['F13_findings_by_kind', 'F14_findings_summary']
CONTEXT = ['F15_community_context']
# The saved results also hold a removed block, F16 years on the official list, and its combinations.
CONFIGURATIONS = {REFERENCE: [], **{block: [block] for block in r3.BLOCKS},
                  'findings_F13_F14': FINDINGS, 'all_three_blocks': FINDINGS + CONTEXT}
KEEP_RULE = round1.KEEP_RULE
KNOWN_STORED_FOLD_ACCURACY = 0.73
METRICS = ['accuracy', 'macro_f1', 'high_recall', 'high_to_low']


def evaluate(rows, blocks, plan):
    numeric = f3.NUMERIC + [k for b in blocks for k in r3.BLOCKS[b]]
    X = rv.matrix(rows, numeric, f3.CATEGORICAL)
    y = np.array([r['priority_rank'] for r in rows])
    out = {}
    for name, pairs in plan.items():
        per_split = []
        for train, validation in pairs:
            fitted = round1.model(numeric, f3.CATEGORICAL).fit(X[train], y[train])
            m = category_metrics(y[validation], fitted.predict(X[validation]))
            per_split.append({k: m[k] for k in METRICS})
        out[name] = per_split
    return out, len(numeric) + len(f3.CATEGORICAL)


def run(database='data/amlp.sqlite', out='artifacts/feature_research_v3'):
    out = Path(out)
    target = out / 'development_comparison.json'
    if target.exists():
        raise ValueError('Comparison already saved; preserve it and use a new output directory.')
    r3.ensure(database)
    rows = [r for r in r3.load(database, label_roles=['development']) if r['role'] == 'development']
    if len(rows) != 1800:
        raise ValueError('Expected 1800 development sites')
    y = np.array([r['priority_rank'] for r in rows])
    plan = round1.splits(y, np.array([r['cv_fold'] for r in rows]))
    raw, result = {}, {}
    for name, blocks in CONFIGURATIONS.items():
        raw[name], inputs = evaluate(rows, blocks, plan)
        if name == REFERENCE:
            stored = float(np.mean([s['accuracy'] for s in raw[name]['stored_folds']]))
            if abs(stored - KNOWN_STORED_FOLD_ACCURACY) > 1e-9:
                raise ValueError(f'The reference does not reproduce the saved result: {stored}')
        reference = raw[REFERENCE]
        result[name] = {'blocks': blocks, 'inputs': inputs,
                        **{split: round1.summarise(raw[name][split], None if name == REFERENCE else reference[split]) for split in plan}}
        if name != REFERENCE:
            d, rule = result[name]['repeated'], KEEP_RULE['keep_when']
            result[name]['meets_keep_rule'] = bool(d['accuracy_difference'] >= rule['accuracy_gain_at_least'] and d['macro_f1_difference'] >= 0
                                                   and d['high_recall_difference'] >= -rule['high_recall_drop_at_most'])
        print(f"{name:24s} inputs={inputs:2d} stored acc={result[name]['stored_folds']['accuracy']:.4f} "
              f"repeated acc={result[name]['repeated']['accuracy']:.4f} f1={result[name]['repeated']['macro_f1']:.4f} "
              f"high_recall={result[name]['repeated']['high_recall']:.4f}", flush=True)
    document = {'scope': 'Development cross-validation only. No held-out or December label was read.', 'development_sites': len(rows),
                'recipe': {'estimator': 'sklearn.ensemble.HistGradientBoostingClassifier', 'parameters': BOOSTED},
                'splits': {'stored_folds': 3, 'repeated': f'{len(round1.REPEAT_SEEDS)} repeats of stratified 3-fold, seeds {round1.REPEAT_SEEDS}'},
                'keep_rule': KEEP_RULE, 'feature_definitions': r3.DEFINITIONS, 'configurations': result,
                'coverage': {k: sum(r[k] is not None for r in rows) for k in r3.FEATURES}}
    out.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, indent=2, allow_nan=False) + '\n')
    return document


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', default='data/amlp.sqlite')
    p.add_argument('--output-dir', default='artifacts/feature_research_v3')
    a = p.parse_args()
    with threadpool_limits(limits=1):
        run(a.database, a.output_dir)
