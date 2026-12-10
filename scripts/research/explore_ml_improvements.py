"""Exploratory development-only feature ablation. Never evaluates the exposed test set."""

from collections import defaultdict, Counter
from datetime import date
import json, sqlite3
from pathlib import Path
from statistics import median
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from threadpoolctl import threadpool_limits
import sys

if __package__:
    from ..features_v2 import EXTRA_CAT, EXTRA_NUM, derive
    from ..train_ml import FEATURES, category_metrics
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from features_v2 import EXTRA_CAT, EXTRA_NUM, derive
    from train_ml import FEATURES, category_metrics


def run(database="data/amlp.sqlite", out="artifacts/improvement_research"):
    out = Path(out)
    if (out / "development_results.json").exists():
        raise ValueError("Preserve existing exploration outputs")
    c = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    # No held-out labels or scores are loaded for this experiment.
    rs = c.execute(
        "SELECT f.*,t.priority_rank,s.cv_fold FROM ml_features f JOIN ml_targets t USING(dataset_version,location_id) JOIN ml_splits s USING(dataset_version,location_id) WHERE f.dataset_version='latest_v1' AND s.role='development' ORDER BY location_id"
    ).fetchall()
    allsites = [r[0] for r in c.execute("SELECT location_id FROM ml_features WHERE dataset_version='latest_v1'")]
    extra, prov = derive(c, allsites)
    with sqlite3.connect(database) as w:
        w.execute(
            "CREATE TABLE IF NOT EXISTS ml_feature_candidates(candidate_version TEXT,location_id TEXT,features_json TEXT NOT NULL,provenance_json TEXT NOT NULL,PRIMARY KEY(candidate_version,location_id))"
        )
        w.executemany(
            "INSERT INTO ml_feature_candidates VALUES(?,?,?,?)",
            [("research_v1", s, json.dumps(extra[s]), json.dumps(prov[s])) for s in allsites],
        )
    result = {
        "scope": "Exploratory development CV only; original 450-site test partition is not evaluated.",
        "development_sites": len(rs),
        "additional_features": EXTRA_NUM + EXTRA_CAT,
        "coverage": {k: sum(extra[s][k] is not None for s in extra) for k in EXTRA_NUM + EXTRA_CAT},
        "experiments": [],
        "caveats": [
            "Some derived features retain field codes as categories, without interpreting severity.",
            "Geography/basin may capture regional practice; not evidence of transfer to new regions.",
            "Current GIS export and inspection record history are not contemporaneous versions of earlier labels.",
            "Counts are recorded-document counts, not active hazards.",
            "Reclamation codes excluded because populated fields are stale and require code/era interpretation.",
        ],
    }
    y = np.array([r["priority_rank"] for r in rs])
    folds = np.array([r["cv_fold"] for r in rs])
    for version in ["baseline", "derived", "derived_without_basin"]:
        nums = FEATURES[:-1] + (EXTRA_NUM if version != "baseline" else [])
        cats = FEATURES[-1:] + (
            [k for k in EXTRA_CAT if k != "basin" or version == "derived"] if version != "baseline" else []
        )
        X = np.array(
            [
                [np.nan if (v := (r[k] if k in FEATURES else extra[r["location_id"]][k])) is None else v for k in nums]
                + [(r[k] if k in FEATURES else extra[r["location_id"]][k]) or "Unknown" for k in cats]
                for r in rs
            ],
            dtype=object,
        )
        pre = lambda: ColumnTransformer(
            [
                (
                    "num",
                    SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
                    list(range(len(nums))),
                ),
                (
                    "cat",
                    OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                    list(range(len(nums), len(nums) + len(cats))),
                ),
            ]
        )
        for name, est in [
            (
                "forest",
                RandomForestClassifier(n_estimators=100, max_depth=10, min_samples_leaf=5, random_state=42, n_jobs=1),
            ),
            (
                "boosted",
                HistGradientBoostingClassifier(
                    max_iter=150,
                    max_leaf_nodes=15,
                    learning_rate=0.05,
                    l2_regularization=1.0,
                    early_stopping=False,
                    random_state=42,
                ),
            ),
        ]:
            metrics = []
            for fold in range(3):
                model = Pipeline([("pre", pre()), ("model", est)])
                tr = folds != fold
                va = ~tr
                model.fit(X[tr], y[tr])
                metrics.append(category_metrics(y[va], model.predict(X[va])))
            row = {
                "features": version,
                "model": name,
                "folds": metrics,
                "accuracy_mean": float(np.mean([m["accuracy"] for m in metrics])),
                "macro_f1_mean": float(np.mean([m["macro_f1"] for m in metrics])),
                "high_recall_mean": float(np.mean([m["high_recall"] for m in metrics])),
            }
            result["experiments"].append(row)
            print({k: v for k, v in row.items() if k != "folds"}, flush=True)
    out.mkdir(parents=True, exist_ok=True)
    (out / "development_results.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        run()
