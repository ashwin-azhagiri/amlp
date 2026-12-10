"""Measure the 22-input set by development cross-validation, then fit and save `latest_v3`.

Development sites only. Same recipe and same splits as the round 1 feature comparison.
"""
import argparse
import hashlib
import json
import pickle
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

if __package__:
    from . import cross_validation as cv
    from . import features_v2 as fv
    from . import features_v3 as f3
    from .features_v2 import LABELS
    from .train_classifier_v2 import BOOSTED
    from .train_ml import category_metrics
else:
    import cross_validation as cv
    import features_v2 as fv
    import features_v3 as f3
    from features_v2 import LABELS
    from train_classifier_v2 import BOOSTED
    from train_ml import category_metrics


def run(database='data/amlp.sqlite', out='artifacts/model'):
    out = Path(out)
    if (out / 'model.pkl').exists():
        raise ValueError('A saved model exists; preserve it and use a new output directory.')
    f3.ensure(database)
    rows = [r for r in f3.load(database, label_roles=['development']) if r['role'] == 'development']
    if len(rows) != 1800:
        raise ValueError('Expected 1800 development sites')
    y = np.array([r['priority_rank'] for r in rows])
    plan = cv.splits(y, np.array([r['cv_fold'] for r in rows]))
    reference = cv.evaluate(fv.matrix(rows), y, fv.NUMERIC, fv.CATEGORICAL, plan)
    candidate = cv.evaluate(f3.matrix(rows), y, f3.NUMERIC, f3.CATEGORICAL, plan)
    scores = {name: {'inputs_19': cv.summarise(reference[name]), 'inputs_22': cv.summarise(candidate[name], reference[name])} for name in plan}

    X = f3.matrix(rows)
    model = cv.model(f3.NUMERIC, f3.CATEGORICAL).fit(X, y)
    bundle = {'contract_version': f3.CONTRACT_VERSION, 'features': f3.FEATURES, 'numeric': f3.NUMERIC, 'categorical': f3.CATEGORICAL,
              'label_order': LABELS, 'classifier': model}
    data = pickle.dumps(bundle)
    assert np.array_equal(model.predict(X), pickle.loads(data)['classifier'].predict(X))
    training = {'contract_version': f3.CONTRACT_VERSION, 'scope': 'Development sites only. No held-out or December label was read.',
                'development_sites': len(rows), 'features': f3.FEATURES, 'added_to_latest_v2': f3.ADDED,
                'recipe': {'estimator': 'sklearn.ensemble.HistGradientBoostingClassifier', 'parameters': BOOSTED,
                           'preprocessing': 'median imputation with missing indicators; one-hot categories; fit on training rows only',
                           'fit_on': 'all 1,800 development sites'},
                'splits': {'stored_folds': 3, 'repeated': f'{len(cv.REPEAT_SEEDS)} repeats of stratified 3-fold, seeds {cv.REPEAT_SEEDS}'},
                'cross_validation': scores, 'training_fit_accuracy': category_metrics(y, model.predict(X))['accuracy'],
                'artifact_sha256': hashlib.sha256(data).hexdigest()}
    out.mkdir(parents=True, exist_ok=True)
    (out / 'model.pkl').write_bytes(data)
    (out / 'training.json').write_text(json.dumps(training, indent=2, allow_nan=False) + '\n')
    return training


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', default='data/amlp.sqlite')
    p.add_argument('--output-dir', default='artifacts/model')
    a = p.parse_args()
    with threadpool_limits(limits=1):
        result = run(a.database, a.output_dir)
    for split, item in result['cross_validation'].items():
        a19, a22 = item['inputs_19'], item['inputs_22']
        print(f"{split}: 19 inputs acc={a19['accuracy']:.4f} f1={a19['macro_f1']:.4f} high_recall={a19['high_recall']:.4f} | "
              f"22 inputs acc={a22['accuracy']:.4f} f1={a22['macro_f1']:.4f} high_recall={a22['high_recall']:.4f} high_to_low={a22['high_to_low']:.2f} "
              f"gain={a22['accuracy_difference']:+.4f} better_on={a22['splits_better_on_accuracy']}")
    print('training fit', round(result['training_fit_accuracy'], 4), 'sha', result['artifact_sha256'][:12])
