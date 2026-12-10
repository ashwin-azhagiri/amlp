"""Round 2: compare methods on the development sites, with the inputs held fixed.

Development sites only. The 450 held-out sites and December data are never read.
Every model runs on the 19 `latest_v2` inputs and on the 22 `latest_v3` inputs, over the
same splits as round 1: the three stored folds plus ten repeats of stratified three-fold.

Each configuration writes its own result file, so runs can be split across processes
and tracked. `--summarise` combines them.
"""
import sys
import argparse
import json
import time
from pathlib import Path

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import SVC
from threadpoolctl import threadpool_limits

if __package__:
    from .. import cross_validation as cv
    from .. import features_context as rv
    from .. import features_v2 as fv
    from .. import features_v3 as f3
    from ..ml_models import bands
    from ..train_classifier_v2 import BOOSTED, FOREST
    from ..train_ml import category_metrics
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import cross_validation as cv
    import features_context as rv
    import features_v2 as fv
    import features_v3 as f3
    from ml_models import bands
    from train_classifier_v2 import BOOSTED, FOREST
    from train_ml import category_metrics

OUT = Path('artifacts/method_research_v1')
INPUT_SETS = {'inputs_19': (fv.NUMERIC, fv.CATEGORICAL), 'inputs_22': (f3.NUMERIC, f3.CATEGORICAL)}
# Fixed before any result is seen.
MODELS = {
    'R1_boosted_classifier': ('classifier', 'tree', lambda: HistGradientBoostingClassifier(**BOOSTED)),
    'R2_boosted_score_regressor': ('score', 'tree', lambda: HistGradientBoostingRegressor(**BOOSTED)),
    'R3a_boosted_7_leaves': ('classifier', 'tree', lambda: HistGradientBoostingClassifier(**{**BOOSTED, 'max_leaf_nodes': 7})),
    'R3b_boosted_min_leaf_40': ('classifier', 'tree', lambda: HistGradientBoostingClassifier(**{**BOOSTED, 'min_samples_leaf': 40})),
    'R3c_boosted_7_leaves_min_leaf_40': ('classifier', 'tree', lambda: HistGradientBoostingClassifier(**{**BOOSTED, 'max_leaf_nodes': 7, 'min_samples_leaf': 40})),
    'R3d_boosted_regularized_early_stop': ('classifier', 'tree', lambda: HistGradientBoostingClassifier(**{
        **BOOSTED, 'max_leaf_nodes': 7, 'min_samples_leaf': 40, 'max_iter': 300, 'early_stopping': True,
        'validation_fraction': 0.15, 'n_iter_no_change': 10})),
    'R4_random_forest': ('classifier', 'tree', lambda: RandomForestClassifier(**FOREST)),
    'R5_logistic_regression': ('classifier', 'scaled', lambda: LogisticRegression(C=1.0, max_iter=5000)),
    'R6_support_vector_machine': ('classifier', 'scaled', lambda: SVC(kernel='rbf', C=1.0, gamma='scale')),
    'R7a_neural_network_32': ('classifier', 'scaled', lambda: MLPClassifier(
        hidden_layer_sizes=(32,), alpha=1e-3, early_stopping=True, validation_fraction=0.15, n_iter_no_change=20, max_iter=1000, random_state=42)),
    'R7b_neural_network_64_32': ('classifier', 'scaled', lambda: MLPClassifier(
        hidden_layer_sizes=(64, 32), alpha=1e-3, early_stopping=True, validation_fraction=0.15, n_iter_no_change=20, max_iter=1000, random_state=42)),
}
REFERENCE = 'R1_boosted_classifier'
# The reference must reproduce the saved round 1 and `latest_v3` numbers on the stored folds.
KNOWN_STORED_FOLD_ACCURACY = {'inputs_19': 0.7166666666666667, 'inputs_22': 0.73}
METRICS = ['accuracy', 'macro_f1', 'high_recall', 'high_to_low', 'train_accuracy', 'predicted_high_share']


def preprocessor(kind, numeric, categorical):
    """Trees get imputed values with missing indicators. Scaled models also get standardized numerics."""
    steps = [('impute', SimpleImputer(strategy='median', add_indicator=True, keep_empty_features=True))]
    if kind == 'scaled':
        steps.append(('scale', StandardScaler()))
    return ColumnTransformer([
        ('num', Pipeline(steps), list(range(len(numeric)))),
        ('cat', OneHotEncoder(handle_unknown='ignore', sparse_output=False), list(range(len(numeric), len(numeric) + len(categorical))))])


def predict_categories(target, fitted, X):
    """Classifier labels, or score predictions cut at the official 45 and 65."""
    if target == 'classifier':
        return fitted.predict(X), None
    scores = np.clip(fitted.predict(X), 0, 100)
    return bands(scores), scores


def development_scores(database):
    """Official scores for development sites only, keyed by Location ID."""
    db = fv.connect(database)
    rows = db.execute("""SELECT t.location_id, t.priority_score FROM ml_targets t JOIN ml_splits s USING(dataset_version, location_id)
                         WHERE t.dataset_version=? AND s.role='development'""", (fv.BASE_DATASET,)).fetchall()
    db.close()
    return {r[0]: r[1] for r in rows}


def run_configuration(name, input_set, rows, scores, plan, limit=None):
    target, kind, make = MODELS[name]
    numeric, categorical = INPUT_SETS[input_set]
    X = rv.matrix(rows, numeric, categorical)
    y = np.array([r['priority_rank'] for r in rows])
    fit_target = np.array([scores[r['location_id']] for r in rows], dtype=float) if target == 'score' else y
    out = {}
    for split_name, pairs in plan.items():
        per_split = []
        for train, validation in pairs[:limit]:
            fitted = Pipeline([('pre', preprocessor(kind, numeric, categorical)), ('model', make())]).fit(X[train], fit_target[train])
            predicted, predicted_scores = predict_categories(target, fitted, X[validation])
            if not set(predicted) <= set(fv.LABELS):
                raise ValueError(f'{name} produced an unknown category')
            m = category_metrics(y[validation], predicted)
            item = {k: m[k] for k in ['accuracy', 'macro_f1', 'high_recall', 'high_to_low']}
            item['train_accuracy'] = float(np.mean(predict_categories(target, fitted, X[train])[0] == y[train]))
            item['predicted_high_share'] = float(np.mean(predicted == 'High'))
            if predicted_scores is not None:
                item['score_mae'] = float(np.mean(np.abs(predicted_scores - fit_target[validation])))
            per_split.append(item)
        out[split_name] = per_split
    return out


def load_inputs(database):
    rv.ensure(database)
    rows = [r for r in rv.load(database, label_roles=['development']) if r['role'] == 'development']
    scores = development_scores(database)
    if len(rows) != 1800 or set(scores) != {r['location_id'] for r in rows}:
        raise ValueError('Expected 1800 development sites with scores')
    for r in rows:
        if str(bands([scores[r['location_id']]])[0]) != r['priority_rank']:
            raise ValueError('An official score and category disagree')
    y = np.array([r['priority_rank'] for r in rows])
    return rows, scores, cv.splits(y, np.array([r['cv_fold'] for r in rows]))


def run(names, database='data/amlp.sqlite', out=OUT, smoke=False):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows, scores, plan = load_inputs(database)
    for name in names:
        for input_set in INPUT_SETS:
            target = out / f'{name}__{input_set}.json'
            if target.exists() and not smoke:
                print(f'skip {target.name}: already saved', flush=True)
                continue
            started = time.time()
            result = run_configuration(name, input_set, rows, scores, plan, limit=1 if smoke else None)
            stored = float(np.mean([s['accuracy'] for s in result['stored_folds']]))
            if name == REFERENCE and not smoke and abs(stored - KNOWN_STORED_FOLD_ACCURACY[input_set]) > 1e-9:
                raise ValueError(f'The reference does not reproduce the saved result on {input_set}: {stored}')
            seconds = round(time.time() - started, 1)
            if not smoke:
                target.write_text(json.dumps({'model': name, 'input_set': input_set, 'inputs': sum(map(len, INPUT_SETS[input_set])),
                                              'seconds': seconds, 'splits': result}, indent=1) + '\n')
            repeated = float(np.mean([s['accuracy'] for s in result['repeated']]))
            print(f"{'smoke ' if smoke else 'done  '}{name:36s} {input_set} stored={stored:.4f} repeated={repeated:.4f} "
                  f"train={np.mean([s['train_accuracy'] for s in result['repeated']]):.3f} high_share={np.mean([s['predicted_high_share'] for s in result['repeated']]):.3f} {seconds}s", flush=True)


def summarise(out=OUT):
    out = Path(out)
    results = {}
    for name in MODELS:
        for input_set in INPUT_SETS:
            path = out / f'{name}__{input_set}.json'
            if path.exists():
                results[(name, input_set)] = json.loads(path.read_text())
    missing = [f'{n}__{i}' for n in MODELS for i in INPUT_SETS if (n, i) not in results]
    table = {}
    for (name, input_set), item in results.items():
        repeated, stored = item['splits']['repeated'], item['splits']['stored_folds']
        row = {'inputs': item['inputs'], 'seconds': item['seconds'], 'splits': len(repeated),
               **{k: float(np.mean([s[k] for s in repeated])) for k in METRICS},
               'stored_fold_accuracy': float(np.mean([s['accuracy'] for s in stored]))}
        if 'score_mae' in repeated[0]:
            row['score_mae'] = float(np.mean([s['score_mae'] for s in repeated]))
        reference = results.get((REFERENCE, input_set))
        if reference and name != REFERENCE:
            for k in ['accuracy', 'macro_f1', 'high_recall']:
                difference = np.array([s[k] for s in repeated]) - np.array([s[k] for s in reference['splits']['repeated']])
                row[k + '_vs_reference'] = float(difference.mean())
            row['splits_better_than_reference'] = int(np.sum(np.array([s['accuracy'] for s in repeated]) > np.array([s['accuracy'] for s in reference['splits']['repeated']])))
        table.setdefault(name, {})[input_set] = row
    document = {'scope': 'Development cross-validation only. No held-out or December label was read.',
                'splits': {'stored_folds': 3, 'repeated': f'{len(cv.REPEAT_SEEDS)} repeats of stratified 3-fold, seeds {cv.REPEAT_SEEDS}'},
                'reference': REFERENCE, 'missing': missing, 'models': table}
    if not missing:
        (out / 'development_comparison.json').write_text(json.dumps(document, indent=2, allow_nan=False) + '\n')
    return document


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('models', nargs='*', help='model names to run; default is all')
    p.add_argument('--database', default='data/amlp.sqlite')
    p.add_argument('--smoke', action='store_true', help='one split per configuration, nothing saved')
    p.add_argument('--summarise', action='store_true')
    a = p.parse_args()
    if a.summarise:
        print(json.dumps({'missing': summarise()['missing']}))
    else:
        unknown = [m for m in a.models if m not in MODELS]
        if unknown:
            p.exit(2, f'Unknown model: {unknown}\n')
        with threadpool_limits(limits=1):
            run(a.models or list(MODELS), a.database, smoke=a.smoke)
