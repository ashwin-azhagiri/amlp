"""
Train and evaluate Priority Rank classifiers (Low / Medium / High) on the site table.

  python train_models.py --table output/site_model_table.csv --out output/

Evaluation: repeated stratified 5-fold CV (3 repeats). Reports macro F1, balanced
accuracy, weighted F1, per-class P/R/F1, and the "severe miss" rate (true High
predicted Low). Out-of-fold predictions from the best model are saved for the map,
so every site's displayed prediction comes from a model that never saw that site.
"""
import argparse, json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (balanced_accuracy_score, classification_report, confusion_matrix, f1_score)
from sklearn.model_selection import RepeatedStratifiedKFold, StratifiedKFold, cross_val_predict, cross_validate
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

CLASSES = ["Low", "Medium", "High"]
EXCLUDE = {"location_id", "priority_rank", "site_status", "operator", "county",
           "in_usgs_orphan_cohort", "has_ecmc_records"}
CAT = ["basin"]


def make_models(num, cat):
    log_scale = Pipeline([("imp", SimpleImputer(strategy="median", add_indicator=True)),
                          ("log", FunctionTransformer(lambda X: np.sign(X) * np.log1p(np.abs(X)))),
                          ("sc", StandardScaler())])
    pre_lin = ColumnTransformer([("num", log_scale, num),
                                 ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=10), cat)])
    pre_tree = ColumnTransformer([("num", SimpleImputer(strategy="median", add_indicator=True), num),
                                  ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=10), cat)])
    return {
        "Majority class": Pipeline([("pre", pre_tree), ("m", DummyClassifier(strategy="most_frequent"))]),
        "Multinomial logistic regression": Pipeline([("pre", pre_lin), ("m", LogisticRegression(
            max_iter=3000, C=0.5, class_weight="balanced"))]),
        "Decision tree (depth 5)": Pipeline([("pre", pre_tree), ("m", DecisionTreeClassifier(
            max_depth=5, min_samples_leaf=15, class_weight="balanced", random_state=0))]),
        "Random forest": Pipeline([("pre", pre_tree), ("m", RandomForestClassifier(
            n_estimators=500, min_samples_leaf=3, class_weight="balanced_subsample", n_jobs=-1, random_state=0))]),
        "Gradient boosting": Pipeline([("pre", pre_tree), ("m", HistGradientBoostingClassifier(
            learning_rate=0.05, max_iter=300, max_leaf_nodes=15, l2_regularization=1.0,
            class_weight="balanced", random_state=0))]),
    }


def evaluate(df, label, out, save_preds=False):
    feats = [c for c in df.columns if c not in EXCLUDE]
    num = [c for c in feats if c not in CAT]
    X, y = df[feats], df["priority_rank"]
    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=3, random_state=42)
    scoring = {"macro_f1": "f1_macro", "balanced_acc": "balanced_accuracy", "weighted_f1": "f1_weighted",
               "accuracy": "accuracy"}
    res = {}
    for name, model in make_models(num, CAT).items():
        s = cross_validate(model, X, y, cv=cv, scoring=scoring, n_jobs=1)
        res[name] = {k: (float(np.mean(s[f"test_{k}"])), float(np.std(s[f"test_{k}"]))) for k in scoring}
        print(f"  {name:34s} macroF1 {res[name]['macro_f1'][0]:.3f}±{res[name]['macro_f1'][1]:.3f}  "
              f"balAcc {res[name]['balanced_acc'][0]:.3f}  acc {res[name]['accuracy'][0]:.3f}")
    best = max((n for n in res if n != "Majority class"), key=lambda n: res[n]["macro_f1"][0])
    model = make_models(num, CAT)[best]
    skf = StratifiedKFold(5, shuffle=True, random_state=7)
    proba = cross_val_predict(model, X, y, cv=skf, method="predict_proba")
    classes = sorted(y.unique())
    pred = np.array(classes)[proba.argmax(1)]
    cm = confusion_matrix(y, pred, labels=CLASSES)
    rep = classification_report(y, pred, labels=CLASSES, output_dict=True, zero_division=0)
    severe = int(((y == "High") & (pred == "Low")).sum())
    summary = {"dataset": label, "n_sites": int(len(df)), "class_counts": y.value_counts().to_dict(),
               "n_features": len(feats), "cv_results": res, "best_model": best,
               "oof_confusion_matrix": {"labels": CLASSES, "matrix": cm.tolist()},
               "oof_report": rep, "oof_macro_f1": float(f1_score(y, pred, average="macro")),
               "oof_balanced_acc": float(balanced_accuracy_score(y, pred)),
               "severe_high_as_low": severe, "n_true_high": int((y == "High").sum())}
    if save_preds:
        P = pd.DataFrame(proba, columns=[f"p_{c.lower()}" for c in classes])
        P.insert(0, "pred_rank", pred); P.insert(0, "location_id", df["location_id"].values)
        P.to_csv(out / "site_predictions.csv", index=False)
        # permutation importance on a held-out 25% split
        from sklearn.model_selection import train_test_split
        Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, stratify=y, random_state=1)
        model.fit(Xtr, ytr)
        pi = permutation_importance(model, Xte, yte, scoring="f1_macro", n_repeats=15, random_state=0, n_jobs=-1)
        imp = pd.DataFrame({"feature": feats, "importance": pi.importances_mean, "std": pi.importances_std}) \
            .sort_values("importance", ascending=False)
        imp.to_csv(out / "permutation_importance.csv", index=False)
        summary["top_features"] = imp.head(15).round(4).to_dict("records")
        # interpretable tree rules for the write-up
        from sklearn.tree import export_text
        dt = make_models(num, CAT)["Decision tree (depth 5)"]
        dt.set_params(m__max_depth=3).fit(X, y)
        names = list(dt.named_steps["pre"].get_feature_names_out())
        (out / "decision_tree_rules.txt").write_text(export_text(dt.named_steps["m"], feature_names=names))
    return summary


def main(a):
    out = Path(a.out); out.mkdir(exist_ok=True, parents=True)
    t = pd.read_csv(a.table)
    results = []
    main_df = t[t["has_ecmc_records"]].reset_index(drop=True)
    print(f"[A] All labeled sites with ECMC inspection records (n={len(main_df)})")
    results.append(evaluate(main_df, "A: all labeled sites with ECMC records", out, save_preds=True))
    sub = main_df[main_df["in_usgs_orphan_cohort"]].reset_index(drop=True)
    print(f"[B] Subset in USGS 2026 orphan-well cohort (n={len(sub)})")
    results.append(evaluate(sub, "B: USGS orphan-well cohort only", out))
    print("[C] Sensitivity: drop remaining_wells_to_plug and well-count features")
    drop = ["remaining_wells_to_plug", "n_wells_seen"]
    results.append(evaluate(main_df.drop(columns=drop), "C: A without well-count features", out))
    (out / "model_results.json").write_text(json.dumps(results, indent=2, default=str))
    for r in results:
        print(f"{r['dataset']}: best={r['best_model']} OOF macroF1={r['oof_macro_f1']:.3f} "
              f"severe High->Low={r['severe_high_as_low']}/{r['n_true_high']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", default="output/site_model_table.csv")
    ap.add_argument("--out", default="output")
    main(ap.parse_args())
