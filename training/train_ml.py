"""Train and evaluate the eight-feature models (bounded score regressor and random forest):
three-fold selection on the 1,800 development sites, then one evaluation on the 450 held-out sites."""

import argparse
import hashlib
import csv
import importlib.metadata
import platform
import json
import pickle
import sqlite3
from pathlib import Path

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    root_mean_squared_error,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from threadpoolctl import threadpool_limits

if __package__:
    from .ml_models import ScaledSigmoidRegressor, bands
else:
    from ml_models import ScaledSigmoidRegressor, bands

FEATURES = [
    "remaining_wells",
    "linked_well_count",
    "oldest_well_age",
    "median_measured_depth",
    "median_vertical_depth",
    "inspection_recency_days",
    "recent_inspection_count",
    "predominant_well_class",
]
LABELS = ["Low", "Medium", "High"]


def matrix(rows):
    return np.array(
        [[np.nan if r[k] is None else r[k] for k in FEATURES[:-1]] + [r[FEATURES[-1]] or "Unknown"] for r in rows],
        dtype=object,
    )


def preprocessor(scale):
    numeric = [("impute", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True))]
    if scale:
        numeric.append(("scale", StandardScaler()))
    return ColumnTransformer(
        [
            ("numeric", Pipeline(numeric), list(range(7))),
            ("class", OneHotEncoder(handle_unknown="ignore", sparse_output=False), [7]),
        ]
    )


def category_metrics(y, p):
    return {
        "macro_f1": float(f1_score(y, p, labels=LABELS, average="macro", zero_division=0)),
        "accuracy": float(np.mean(y == p)),
        "high_recall": float(np.mean(p[y == "High"] == "High")) if np.any(y == "High") else 0.0,
        "high_to_low": int(np.sum((y == "High") & (p == "Low"))),
        "confusion_matrix": confusion_matrix(y, p, labels=LABELS).tolist(),
        "classification_report": classification_report(y, p, labels=LABELS, zero_division=0, output_dict=True),
    }


def score_metrics(y, p):
    return {"mae": float(mean_absolute_error(y, p)), "rmse": float(root_mean_squared_error(y, p))}


def select_category_path(paths):
    best = max(np.mean([f["macro_f1"] for f in fs]) for fs in paths.values())
    eligible = [k for k, fs in paths.items() if np.mean([f["macro_f1"] for f in fs]) >= best - 0.01]
    return max(
        eligible,
        key=lambda k: (
            np.mean([f["high_recall"] for f in paths[k]]),
            -sum(f["high_to_low"] for f in paths[k]),
            k == "score_bands",
        ),
    )


def run(database, version, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if (out / "results.json").exists() or (out / "bundle.pkl").exists():
        raise ValueError("Evaluation/artifact exists; preserve it and use a new output directory.")
    db = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    rows = db.execute(
        "SELECT f.*,t.priority_score,t.priority_rank,s.role,s.cv_fold,s.group_id FROM ml_features f JOIN ml_targets t USING(dataset_version,location_id) JOIN ml_splits s USING(dataset_version,location_id) WHERE dataset_version=? ORDER BY location_id",
        (version,),
    ).fetchall()
    if len(rows) != 2250:
        raise ValueError("Expected 2250 supervised sites")
    if (
        db.execute("SELECT build_status FROM ml_dataset_registry WHERE dataset_version=?", (version,)).fetchone()[0]
        != "frozen"
    ):
        raise ValueError("Dataset must be frozen")
    X = matrix(rows)
    scores = np.array([r["priority_score"] for r in rows])
    y = np.array([r["priority_rank"] for r in rows])
    dev = np.array([r["role"] == "development" for r in rows])
    test = ~dev
    folds = np.array([r["cv_fold"] if r["cv_fold"] is not None else -1 for r in rows])
    assert set(r["group_id"] for r in rows if r["role"] == "development").isdisjoint(
        r["group_id"] for r in rows if r["role"] == "test"
    )
    results = {
        "dataset_version": version,
        "features": FEATURES,
        "label_order": LABELS,
        "development_sites": int(dev.sum()),
        "test_sites": int(test.sum()),
        "cv": [],
        "runtime": {
            "python": platform.python_version(),
            **{k: importlib.metadata.version(k) for k in ["numpy", "scikit-learn", "matplotlib"]},
        },
        "score_training": {"learning_rate": 0.05, "epochs": 5000, "loss": "normalized MSE plus L2"},
        "dataset_contract": dict(
            db.execute("SELECT * FROM ml_dataset_registry WHERE dataset_version=?", (version,)).fetchone()
        ),
    }
    configs = [("score", {"regularization": v}) for v in [0.0, 0.001, 0.01]] + [
        ("classifier", {"max_depth": d, "min_samples_leaf": l}) for d in [5, 10] for l in [5, 15]
    ]
    for family, params in configs:
        record = {"family": family, "params": params, "folds": []}
        for fold in range(3):
            tr = dev & (folds != fold)
            va = dev & (folds == fold)
            model = Pipeline(
                [
                    ("preprocess", preprocessor(family == "score")),
                    (
                        "model",
                        ScaledSigmoidRegressor(**params)
                        if family == "score"
                        else RandomForestClassifier(n_estimators=100, random_state=42, n_jobs=1, **params),
                    ),
                ]
            )
            model.fit(X[tr], scores[tr] if family == "score" else y[tr])
            p = model.predict(X[va])
            detail = {
                "fold": fold,
                "validation": score_metrics(scores[va], p) if family == "score" else category_metrics(y[va], p),
            }
            if family == "score":
                detail["banded"] = category_metrics(y[va], bands(p))
                detail["training"] = score_metrics(scores[tr], model.predict(X[tr]))
                est = model.named_steps["model"]
                detail["diagnostics"] = diagnostics(est)
            else:
                detail["training"] = category_metrics(y[tr], model.predict(X[tr]))
            record["folds"].append(detail)
        key = "mae" if family == "score" else "macro_f1"
        values = [f["validation"][key] for f in record["folds"]]
        record["mean"] = float(np.mean(values))
        record["std"] = float(np.std(values))
        results["cv"].append(record)
        print(f"{family} {params}: {key}={record['mean']:.4f}", flush=True)
    sc = [r for r in results["cv"] if r["family"] == "score"]
    cl = [r for r in results["cv"] if r["family"] == "classifier"]
    score_best = min(sc, key=lambda r: r["mean"])
    score_best = max(
        [r for r in sc if r["mean"] <= score_best["mean"] + 0.1], key=lambda r: r["params"]["regularization"]
    )
    best = max(r["mean"] for r in cl)
    classifier_best = max(
        [r for r in cl if r["mean"] >= best - 0.01],
        key=lambda r: (
            np.mean([f["validation"]["high_recall"] for f in r["folds"]]),
            -sum(f["validation"]["high_to_low"] for f in r["folds"]),
            -r["params"]["max_depth"],
            r["params"]["min_samples_leaf"],
        ),
    )
    results["selected"] = {"score": score_best["params"], "classifier": classifier_best["params"]}
    scorecat = np.mean([f["banded"]["macro_f1"] for f in score_best["folds"]])
    paths = {
        "score_bands": [f["banded"] for f in score_best["folds"]],
        "classifier": [f["validation"] for f in classifier_best["folds"]],
    }
    results["preferred_category_path"] = select_category_path(paths)
    # All selection is complete before final test predictions.
    bundle = {"dataset_version": version, "features": FEATURES, "source_snapshot": "gis_2026_11_08"}
    for family, selected in [("score", score_best), ("classifier", classifier_best)]:
        estimator = (
            ScaledSigmoidRegressor(**selected["params"])
            if family == "score"
            else RandomForestClassifier(n_estimators=100, random_state=42, n_jobs=1, **selected["params"])
        )
        bundle[family] = Pipeline([("preprocess", preprocessor(family == "score")), ("model", estimator)])
        bundle[family].fit(X[dev], scores[dev] if family == "score" else y[dev])
    ps = bundle["score"].predict(X[test])
    pc = bundle["classifier"].predict(X[test])
    majority = max(LABELS, key=lambda k: np.sum(y[dev] == k))
    results["test"] = {
        "score": score_metrics(scores[test], ps),
        "score_bands": category_metrics(y[test], bands(ps)),
        "classifier": category_metrics(y[test], pc),
        "median_score_baseline": score_metrics(scores[test], np.full(test.sum(), np.median(scores[dev]))),
        "majority_category_baseline": category_metrics(y[test], np.full(test.sum(), majority)),
        "disagreement_count": int(np.sum(pc != bands(ps))),
    }
    results["score_diagnostics"] = diagnostics(bundle["score"].named_steps["model"])
    results["test_subgroups"] = {}
    for name, mask in [
        ("wells_remaining", np.array([r["remaining_wells"] is not None and r["remaining_wells"] > 0 for r in rows])),
        ("zero_remaining", np.array([r["remaining_wells"] == 0 for r in rows])),
        ("missing_depth", np.array([r["median_measured_depth"] is None for r in rows])),
    ]:
        m = mask[test]
        if m.any():
            results["test_subgroups"][name] = {
                "n": int(m.sum()),
                "score": score_metrics(scores[test][m], ps[m]),
                "classifier": category_metrics(y[test][m], pc[m]),
            }
    results["baseline_cv"] = []
    for f in range(3):
        tr = dev & (folds != f)
        va = dev & (folds == f)
        maj = max(LABELS, key=lambda k: np.sum(y[tr] == k))
        results["baseline_cv"].append(
            {
                "fold": f,
                "score": score_metrics(scores[va], np.full(va.sum(), np.median(scores[tr]))),
                "classifier": category_metrics(y[va], np.full(va.sum(), maj)),
            }
        )
    with (out / "test_predictions.csv").open("w") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "location_id",
                "official_score",
                "official_category",
                "predicted_score",
                "predicted_category",
                "score_derived_category",
            ]
        )
        for r, sp, cp, bp in zip([r for r in rows if r["role"] == "test"], ps, pc, bands(ps)):
            writer.writerow([r["location_id"], r["priority_score"], r["priority_rank"], sp, cp, bp])
    data = pickle.dumps(bundle)
    (out / "bundle.pkl").write_bytes(data)
    reloaded = pickle.loads(data)
    assert np.allclose(ps, reloaded["score"].predict(X[test]))
    assert np.array_equal(pc, reloaded["classifier"].predict(X[test]))
    results["artifact_sha256"] = hashlib.sha256(data).hexdigest()
    results["limitations"] = [
        "Single retrieval snapshot; not future-year validation.",
        "Official decisions, not independent physical risk.",
        "Inspection coverage/receipt history unknown.",
        "One sigmoid of a linear sum cannot represent arbitrary interactions.",
        "Score/class models may disagree.",
    ]
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots()
    ax.scatter(scores[test], ps, s=10, alpha=0.5)
    ax.plot([0, 100], [0, 100], "k--")
    ax.set(xlabel="Official score", ylabel="Predicted score")
    fig.savefig(out / "score_predictions.png")
    plt.close(fig)
    fig, ax = plt.subplots()
    ax.plot(bundle["score"].named_steps["model"].loss_history_)
    ax.set(xlabel="Epoch", ylabel="Training objective")
    fig.savefig(out / "loss.png")
    plt.close(fig)
    fig, ax = plt.subplots()
    cm = np.array(results["test"]["classifier"]["confusion_matrix"])
    ax.imshow(cm)
    ax.set(
        xticks=range(3), yticks=range(3), xticklabels=LABELS, yticklabels=LABELS, xlabel="Predicted", ylabel="Official"
    )
    for (i, j), v in np.ndenumerate(cm):
        ax.text(j, i, str(v), ha="center", va="center")
    fig.savefig(out / "confusion_matrix.png")
    plt.close(fig)
    (out / "results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    with sqlite3.connect(database) as w:
        w.execute("UPDATE meta_pipeline_state SET value='complete' WHERE key='ml'")
        w.execute(
            "UPDATE meta_layer_contracts SET state='complete',purpose='Versioned site features, official score/category targets and stored disjoint evaluation splits' WHERE layer_name='ml'"
        )
    print(json.dumps(results["test"], indent=2))


def diagnostics(est):
    return {
        "initial_loss": float(est.loss_history_[0]),
        "final_loss": float(est.loss_history_[-1]),
        "gradient_norm": float(est.gradient_norm_),
        "saturation_fraction": float(est.diagnostics_["near_endpoint_fraction"]),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--database", default="data/amlp.sqlite")
    p.add_argument("--version", default="latest_v1")
    p.add_argument("--output-dir", default="artifacts/latest_v1")
    a = p.parse_args()
    with threadpool_limits(limits=1):
        run(a.database, a.version, a.output_dir)
