"""
Export a compact random forest that the map page can run in the browser, so an
uploaded JSON site can be scored without a server.

  python export_browser_model.py --table output/site_model_table.csv --out output/browser_model.json

The preprocessing is written out explicitly (median impute + missing flags for the
continuous fields, 0 for counts, basin one-hot) so the JS scorer can reproduce it.
"""
import argparse, json
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import RepeatedStratifiedKFold, cross_val_score

EXCLUDE = {"location_id", "priority_rank", "site_status", "operator", "county",
           "in_usgs_orphan_cohort", "has_ecmc_records", "basin"}
CONTINUOUS = ["years_since_last_insp", "years_since_first_insp", "max_years_in_status", "lat", "lon",
              "mit_max_lossgain", "km_to_nearest_city"]


def matrix(df, spec):
    X = pd.DataFrame(index=df.index)
    for f in spec["numeric"]:
        v = pd.to_numeric(df.get(f), errors="coerce") if f in df else pd.Series(np.nan, index=df.index)
        if f in spec["medians"]:
            X[f"{f}__missing"] = v.isna().astype(float)
            v = v.fillna(spec["medians"][f])
        else:
            v = v.fillna(0)
        X[f] = v
    for b in spec["basins"]:
        X[f"basin={b}"] = (df["basin"] == b).astype(float)
    return X


def main(a):
    t = pd.read_csv(a.table)
    df = t[t["has_ecmc_records"]].reset_index(drop=True)
    numeric = [c for c in df.columns if c not in EXCLUDE]
    spec = {"numeric": numeric,
            "medians": {f: float(df[f].median()) for f in CONTINUOUS if f in numeric},
            "basins": sorted(df["basin"].value_counts()[lambda s: s >= 10].index)}
    X, y = matrix(df, spec), df["priority_rank"]
    rf = RandomForestClassifier(n_estimators=a.trees, max_depth=a.depth, min_samples_leaf=3,
                                class_weight="balanced_subsample", n_jobs=-1, random_state=0)
    cv = cross_val_score(rf, X, y, cv=RepeatedStratifiedKFold(n_splits=5, n_repeats=2, random_state=42),
                         scoring="f1_macro")
    print(f"browser RF ({a.trees} trees, depth {a.depth}): CV macro F1 {cv.mean():.3f} ± {cv.std():.3f}")
    rf.fit(X, y)
    trees = []
    for est in rf.estimators_:
        tr = est.tree_
        val = tr.value[:, 0, :]
        val = val / val.sum(1, keepdims=True)
        trees.append({"f": tr.feature.tolist(), "t": tr.threshold.tolist(),
                      "l": tr.children_left.tolist(), "r": tr.children_right.tolist(),
                      "v": np.round(val, 4).tolist()})
    model = {"classes": rf.classes_.tolist(), "columns": list(X.columns), "spec": spec, "trees": trees,
             "cv_macro_f1": round(float(cv.mean()), 3), "trained_on": int(len(df)),
             "label_snapshot": str(t["snapshot_date"].iloc[0]) if "snapshot_date" in t else "2025-07-01"}
    with open(a.out, "w") as fh:
        json.dump(model, fh, separators=(",", ":"))

    # self-check: re-score with a plain-python tree walk, compare with sklearn
    def walk(x):
        p = np.zeros(len(rf.classes_))
        for tr in trees:
            n = 0
            while tr["l"][n] != -1:
                n = tr["l"][n] if x[tr["f"][n]] <= tr["t"][n] else tr["r"][n]
            p += tr["v"][n]
        return p / len(trees)
    sk = rf.predict_proba(X.values[:200])
    # sklearn compares float32-cast inputs; the JS scorer does the same with Math.fround
    mine = np.array([walk(x.astype(np.float32).astype(np.float64)) for x in X.values[:200]])
    print("max |prob diff| vs sklearn on 200 rows:", float(np.abs(sk - mine).max()))
    import os
    print(f"wrote {a.out} ({os.path.getsize(a.out)/1e6:.2f} MB)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", default="output/site_model_table.csv")
    ap.add_argument("--out", default="output/browser_model.json")
    ap.add_argument("--trees", type=int, default=80)
    ap.add_argument("--depth", type=int, default=12)
    main(ap.parse_args())
