"""Honesty check: CV grouped by former operator, so sites from the same orphaned
operator (often ranked as a batch) never appear in both train and test folds."""
import sys, json
import numpy as np, pandas as pd
from sklearn.model_selection import StratifiedGroupKFold, cross_validate
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from train_models import make_models, EXCLUDE, CAT

t = pd.read_csv("output/site_model_table.csv")
df = t[t["has_ecmc_records"]].reset_index(drop=True)
feats = [c for c in df.columns if c not in EXCLUDE]; num = [c for c in feats if c not in CAT]
groups = df["operator"].str.replace(r"\s*-\s*\d+$", "", regex=True).str.strip()
print("operators:", groups.nunique(), "largest group:", groups.value_counts().iloc[0])
out = {}
for geo in [True, False]:
    f = feats if geo else [c for c in feats if c not in ("lat", "lon", "basin", "km_to_nearest_city")]
    n = [c for c in f if c not in CAT]; cat = [c for c in CAT if c in f]
    for name in ["Multinomial logistic regression", "Random forest", "Gradient boosting"]:
        m = make_models(n, cat)[name]
        s = cross_validate(m, df[f], df["priority_rank"], groups=groups,
                           cv=StratifiedGroupKFold(5, shuffle=True, random_state=0),
                           scoring=["f1_macro", "balanced_accuracy", "accuracy"])
        key = f"{name} | {'with' if geo else 'without'} geography"
        out[key] = {k: round(float(np.mean(s['test_'+k])), 3) for k in ["f1_macro", "balanced_accuracy", "accuracy"]}
        print(key, out[key])
json.dump(out, open("output/grouped_cv_results.json", "w"), indent=2)
