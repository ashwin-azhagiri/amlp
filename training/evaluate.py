"""Score a saved model once on the 450 held-out sites.

Training of this model never reads a held-out label; they are read here. The result is written next to the
model and the script refuses to overwrite it, so the held-out sites are scored only once
per model.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

if __package__:
    from . import features_v2 as fv
    from . import inference
    from .train_ml import category_metrics
else:
    import features_v2 as fv
    import inference
    from train_ml import category_metrics


def evaluate(database, model_dir):
    model_dir = Path(model_dir)
    target = model_dir / "holdout_evaluation.json"
    if target.exists():
        raise ValueError(f"{target} exists. The held-out sites are scored once per model.")
    model = inference.load_model(model_dir)
    rows = [r for r in fv.load(database, label_roles=["test"]) if r["role"] == "test"]
    if len(rows) != 450:
        raise ValueError(f"Expected 450 held-out sites, found {len(rows)}")
    predicted = {r["location_id"]: r["predicted_category"]
                 for r in inference.predict(database, [r["location_id"] for r in rows], model)}
    y = np.array([r["priority_rank"] for r in rows])
    p = np.array([predicted[r["location_id"]] for r in rows])
    metrics = category_metrics(y, p)
    subgroups = {}
    for name, keep in (("wells_remaining", lambda r: (r["remaining_wells"] or 0) > 0),
                       ("no_wells_remaining", lambda r: r["remaining_wells"] == 0)):
        mask = np.array([keep(r) for r in rows])
        subgroups[name] = {"sites": int(mask.sum()), **{k: category_metrics(y[mask], p[mask])[k]
                                                        for k in ("accuracy", "macro_f1", "high_recall", "high_to_low")}}
    result = {"model_version": model["contract_version"], "sites": len(rows),
              "classes": {c: int(np.sum(y == c)) for c in fv.LABELS},
              "accuracy": metrics["accuracy"], "macro_f1": metrics["macro_f1"],
              "high_recall": metrics["high_recall"], "high_to_low": metrics["high_to_low"],
              "confusion_matrix": {"order": fv.LABELS, "rows_official_columns_predicted": metrics["confusion_matrix"]},
              "subgroups": subgroups,
              "note": "These held-out sites were also used to report the two earlier models."}
    target.write_text(json.dumps(result, indent=2) + "\n")
    with (model_dir / "holdout_predictions.csv").open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["location_id", "official_category", "predicted_category"])
        writer.writerows((r["location_id"], r["priority_rank"], predicted[r["location_id"]]) for r in rows)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default="data/amlp.sqlite")
    parser.add_argument("--model-dir", default="artifacts/model")
    args = parser.parse_args()
    print(json.dumps(evaluate(args.database, args.model_dir), indent=2))
