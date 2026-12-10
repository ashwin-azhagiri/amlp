"""Cross-validation helpers shared by model training and the comparison rounds.

Every comparison scores its configurations on the same splits of the 1,800 development sites:
the three stored folds, plus repeated stratified three-fold splits with fixed seeds.
"""
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

if __package__:
    from .train_classifier_v2 import BOOSTED
    from .train_ml import category_metrics
else:
    from train_classifier_v2 import BOOSTED
    from train_ml import category_metrics

# Fixed before any result was seen.
REPEAT_SEEDS = list(range(10))
KEEP_RULE = {'measure': 'mean paired difference from the reference over the repeated splits',
             'keep_when': {'accuracy_gain_at_least': 0.005, 'macro_f1_not_lower': True, 'high_recall_drop_at_most': 0.01}}
METRICS = ['accuracy', 'macro_f1', 'high_recall', 'high_to_low']


def model(numeric, categorical):
    """The boosted-tree recipe: median imputation with missing indicators, one-hot categories."""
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


def evaluate(X, y, numeric, categorical, plan):
    """Fit the recipe on each training split and score it on the matching validation split."""
    out = {}
    for name, pairs in plan.items():
        per_split = []
        for train, validation in pairs:
            fitted = model(numeric, categorical).fit(X[train], y[train])
            m = category_metrics(y[validation], fitted.predict(X[validation]))
            per_split.append({k: m[k] for k in METRICS})
        out[name] = per_split
    return out


def summarise(per_split, reference=None):
    """Mean of each metric, and paired differences from a reference scored on the same splits."""
    summary = {k: float(np.mean([s[k] for s in per_split])) for k in METRICS}
    if reference is not None:
        for k in METRICS:
            difference = np.array([s[k] for s in per_split]) - np.array([s[k] for s in reference])
            summary[k + '_difference'] = float(difference.mean())
            summary[k + '_difference_std'] = float(difference.std(ddof=1))
        summary['splits_better_on_accuracy'] = int(np.sum(np.array([s['accuracy'] for s in per_split]) > np.array([s['accuracy'] for s in reference])))
    return summary
