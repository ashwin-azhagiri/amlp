"""Score one site with the eight-feature models saved in artifacts/latest_v1 (score regressor
and random forest). The application uses inference.py."""

import argparse
import hashlib
import json
import pickle
import sqlite3
from pathlib import Path
from ml_models import bands
from train_ml import FEATURES, matrix


def predict(database, artifact_dir, location_id):
    directory = Path(artifact_dir)
    metadata = json.loads((directory / "results.json").read_text())
    data = (directory / "bundle.pkl").read_bytes()
    if hashlib.sha256(data).hexdigest() != metadata["artifact_sha256"]:
        raise ValueError("Artifact checksum mismatch")
    # Only load trusted local artifacts. Pickle is not a safe external exchange format.
    bundle = pickle.loads(data)
    if bundle["features"] != FEATURES:
        raise ValueError("Unsupported feature contract")
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        r = db.execute(
            "SELECT * FROM ml_features WHERE dataset_version=? AND location_id=?",
            (bundle["dataset_version"], location_id),
        ).fetchone()
        if r is None:
            raise ValueError(f"Unknown site {location_id} for dataset {bundle['dataset_version']}")
        target = db.execute(
            "SELECT priority_score,priority_rank FROM ml_targets WHERE dataset_version=? AND location_id=?",
            (bundle["dataset_version"], location_id),
        ).fetchone()
        split = db.execute(
            "SELECT role FROM ml_splits WHERE dataset_version=? AND location_id=?",
            (bundle["dataset_version"], location_id),
        ).fetchone()
    X = matrix([r])
    score = float(bundle["score"].predict(X)[0])
    category = str(bundle["classifier"].predict(X)[0])
    band = str(bands([score])[0])
    return {
        "location_id": location_id,
        "dataset_version": bundle["dataset_version"],
        "evaluation_role": split["role"] if split else "unranked_not_trained",
        "predicted_score": score,
        "predicted_category": category,
        "score_derived_category": band,
        "models_disagree": category != band,
        "class_probabilities_uncalibrated": dict(
            zip(bundle["classifier"].classes_.tolist(), bundle["classifier"].predict_proba(X)[0].tolist())
        ),
        "official_observed": dict(target) if target else None,
        "missing_features": [f for f in FEATURES if r[f] is None],
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("location_id")
    p.add_argument("--database", default="data/amlp.sqlite")
    p.add_argument("--artifact-dir", default="artifacts/latest_v1")
    a = p.parse_args()
    try:
        print(json.dumps(predict(a.database, a.artifact_dir, a.location_id), indent=2))
    except (ValueError, FileNotFoundError, sqlite3.Error) as e:
        p.exit(2, f"Prediction error: {e}\n")
