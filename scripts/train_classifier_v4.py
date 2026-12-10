"""Measure the 23-input set by development cross-validation, then fit and save `latest_v4`.

Development sites only. Same recipe and same splits as rounds 1 to 3.
"""
import argparse
import hashlib
import json
import pickle
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

if __package__:
    from . import compare_research_v2 as round1
    from . import compare_research_v3 as round3
    from . import features_v4 as f4
    from .features_v2 import LABELS
    from .train_classifier_v2 import BOOSTED
    from .train_ml import category_metrics
else:
    import compare_research_v2 as round1
    import compare_research_v3 as round3
    import features_v4 as f4
    from features_v2 import LABELS
    from train_classifier_v2 import BOOSTED
    from train_ml import category_metrics


def run(database='data/amlp.sqlite', out='artifacts/latest_v4'):
    out = Path(out)
    if (out / 'model.pkl').exists():
        raise ValueError('A saved model exists; preserve it and use a new output directory.')
    f4.ensure(database)
    rows = [r for r in f4.load(database, label_roles=['development']) if r['role'] == 'development']
    if len(rows) != 1800:
        raise ValueError('Expected 1800 development sites')
    y = np.array([r['priority_rank'] for r in rows])
    plan = round1.splits(y, np.array([r['cv_fold'] for r in rows]))
    reference, _ = round3.evaluate(rows, [], plan)
    candidate, _ = round3.evaluate(rows, f4.BLOCKS, plan)
    cv = {name: {'inputs_22': round1.summarise(reference[name]), 'inputs_23': round1.summarise(candidate[name], reference[name])} for name in plan}

    X = f4.matrix(rows)
    model = round1.model(f4.NUMERIC, f4.CATEGORICAL).fit(X, y)
    bundle = {'contract_version': f4.CONTRACT_VERSION, 'features': f4.FEATURES, 'numeric': f4.NUMERIC, 'categorical': f4.CATEGORICAL,
              'label_order': LABELS, 'classifier': model}
    data = pickle.dumps(bundle)
    assert np.array_equal(model.predict(X), pickle.loads(data)['classifier'].predict(X))
    training = {'contract_version': f4.CONTRACT_VERSION, 'scope': 'Development sites only. No held-out or December label was read.',
                'development_sites': len(rows), 'features': f4.FEATURES, 'added_to_latest_v3': f4.ADDED,
                'recipe': {'estimator': 'sklearn.ensemble.HistGradientBoostingClassifier', 'parameters': BOOSTED,
                           'preprocessing': 'median imputation with missing indicators; one-hot categories; fit on training rows only',
                           'fit_on': 'all 1,800 development sites'},
                'splits': {'stored_folds': 3, 'repeated': f'{len(round1.REPEAT_SEEDS)} repeats of stratified 3-fold, seeds {round1.REPEAT_SEEDS}'},
                'cross_validation': cv, 'training_fit_accuracy': category_metrics(y, model.predict(X))['accuracy'],
                'artifact_sha256': hashlib.sha256(data).hexdigest()}
    out.mkdir(parents=True, exist_ok=True)
    (out / 'model.pkl').write_bytes(data)
    (out / 'training.json').write_text(json.dumps(training, indent=2, allow_nan=False) + '\n')
    return training


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', default='data/amlp.sqlite')
    p.add_argument('--output-dir', default='artifacts/latest_v4')
    a = p.parse_args()
    with threadpool_limits(limits=1):
        result = run(a.database, a.output_dir)
    for split, item in result['cross_validation'].items():
        a22, a23 = item['inputs_22'], item['inputs_23']
        print(f"{split}: 22 inputs acc={a22['accuracy']:.4f} | 23 inputs acc={a23['accuracy']:.4f} f1={a23['macro_f1']:.4f} "
              f"high_recall={a23['high_recall']:.4f} high_to_low={a23['high_to_low']:.2f} gain={a23['accuracy_difference']:+.4f} better_on={a23['splits_better_on_accuracy']}")
    print('training fit', round(result['training_fit_accuracy'], 4), 'sha', result['artifact_sha256'][:12])
