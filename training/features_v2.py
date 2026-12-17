"""The 19-input feature contract `latest_v2`: the eight `latest_v1` inputs plus 11 derived inputs.

Cohort, labels and splits are the stored `latest_v1` ones. The derived values live in
`ml_feature_candidates` under `research_v1`. Labels are loaded only for the roles asked for,
so development-only code cannot read held-out labels by accident.
"""

import json
import sqlite3
from collections import defaultdict
from datetime import date

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder

if __package__:
    from . import features as site_features
    from .train_ml import FEATURES as BASE_FEATURES, LABELS
else:
    import features as site_features
    from train_ml import FEATURES as BASE_FEATURES, LABELS

# The 11 derived inputs, computed from the harmonized site, well and inspection tables.
EXTRA_NUM = [
    "source_total_wells",
    "max_measured_depth",
    "median_well_age",
    "median_ground_elevation",
    "corrective_action_documents_3y",
    "spill_documents_all_history",
    "fraction_status_PA",
    "fraction_status_SI",
    "fraction_status_PR",
    "median_status_age_days",
]
EXTRA_CAT = ["basin"]


def derive(c, sites):
    extra = {s: dict.fromkeys(EXTRA_NUM + EXTRA_CAT) for s in sites}
    provenance = {
        s: {"well_observation_ids": [], "reclamation_raw_keys": [], "inspection_child_raw_keys": []} for s in sites
    }
    for r in c.execute("SELECT * FROM harm_site_snapshots WHERE snapshot_id='gis_2026_11_08'"):
        if r["location_id"] in extra:
            extra[r["location_id"]]["source_total_wells"] = r["total_wells"]
            extra[r["location_id"]]["basin"] = r["basin"]
    wells = defaultdict(list)
    for r in c.execute("SELECT * FROM harm_well_observations WHERE snapshot_id='gis_2026_11_08' AND api10 IS NOT NULL"):
        if r["location_id"] in extra:
            wells[r["location_id"]].append(r)
    cutoff = date.fromisoformat(CUTOFF)
    for site, rs in wells.items():
        extra[site].update(site_features.well_values(rs, cutoff))
        provenance[site]["well_observation_ids"] = [r["observation_id"] for r in rs]
    actions, spills, keys = site_features.inspection_documents(c, CUTOFF, RECENT_START)
    history = {
        r[0]
        for r in c.execute(
            "SELECT location_id FROM ml_features WHERE dataset_version=? AND inspection_recency_days IS NOT NULL",
            (BASE_DATASET,),
        )
    }
    for s in sites:
        provenance[s]["inspection_child_raw_keys"] = keys.get(s, [])
        if s in history:
            extra[s]["corrective_action_documents_3y"] = len(actions[s])
            extra[s]["spill_documents_all_history"] = len(spills[s])
    return extra, provenance


CONTRACT_VERSION = "latest_v2"
BASE_DATASET = "latest_v1"
CANDIDATE_VERSION = "research_v1"
SNAPSHOT = "gis_2026_11_08"
CUTOFF = "2026-11-08"
RECENT_START = "2023-11-08"

NUMERIC = BASE_FEATURES[:-1] + EXTRA_NUM
CATEGORICAL = BASE_FEATURES[-1:] + EXTRA_CAT
FEATURES = NUMERIC + CATEGORICAL
# Never model inputs: the official priority in any form, identifiers, names and split bookkeeping.
FORBIDDEN = {
    "priority_score",
    "priority_rank",
    "PrioritySc",
    "PriorityRa",
    "score",
    "rank",
    "category",
    "location_id",
    "operator_number",
    "well_name",
    "county",
    "statuses_json",
    "role",
    "cv_fold",
}

DERIVED_DEFINITIONS = {
    "source_total_wells": {
        "source": "harm_site_snapshots.total_wells",
        "units": "count",
        "aggregation": "source site count as published",
    },
    "max_measured_depth": {
        "source": "current GIS measured_depth",
        "units": "feet",
        "aggregation": "maximum across APIs; positive values only; conflicting values per API dropped",
    },
    "median_well_age": {
        "source": "current GIS spud_date",
        "units": "years",
        "aggregation": "median across APIs of days/365.25 to the cutoff; future dates dropped",
    },
    "median_ground_elevation": {
        "source": "current GIS ground_elevation",
        "units": "feet",
        "aggregation": "median across APIs; positive values only",
    },
    "corrective_action_documents_3y": {
        "source": "harm_inspection_children correctiveactions",
        "units": "documents",
        "aggregation": "distinct inspections with a nonblank action dated in the three years to the cutoff; NULL without known inspection history",
    },
    "spill_documents_all_history": {
        "source": "harm_inspection_children spills",
        "units": "documents",
        "aggregation": "distinct inspections with a spill record up to the cutoff; NULL without known inspection history",
    },
    "fraction_status_PA": {
        "source": "current GIS well_status",
        "units": "fraction",
        "aggregation": "share of APIs with one unambiguous status equal to PA",
    },
    "fraction_status_SI": {
        "source": "current GIS well_status",
        "units": "fraction",
        "aggregation": "share of APIs with one unambiguous status equal to SI",
    },
    "fraction_status_PR": {
        "source": "current GIS well_status",
        "units": "fraction",
        "aggregation": "share of APIs with one unambiguous status equal to PR",
    },
    "median_status_age_days": {
        "source": "current GIS status_date",
        "units": "days",
        "aggregation": "median across APIs of days from the status date to the cutoff; future dates dropped",
    },
    "basin": {"source": "harm_site_snapshots.basin", "units": "categorical", "aggregation": "source site value"},
}


def connect(database):
    db = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def load(database, label_roles=()):
    """One dict per open site, ordered by Location ID, with all 19 inputs.

    `label_roles` lists the split roles whose official category may be returned.
    Other sites get `priority_rank=None`. The official score is never returned.
    """
    label_roles = set(label_roles)
    if not label_roles <= {"development", "test"}:
        raise ValueError("Unknown split role")
    db = connect(database)
    rows = db.execute(
        """SELECT f.*, c.features_json, s.role, s.cv_fold, s.group_id, t.priority_rank
           FROM ml_features f
           LEFT JOIN ml_feature_candidates c ON c.candidate_version=? AND c.location_id=f.location_id
           LEFT JOIN ml_splits s ON s.dataset_version=f.dataset_version AND s.location_id=f.location_id
           LEFT JOIN ml_targets t ON t.dataset_version=f.dataset_version AND t.location_id=f.location_id
           WHERE f.dataset_version=? ORDER BY f.location_id""",
        (CANDIDATE_VERSION, BASE_DATASET),
    ).fetchall()
    result = []
    for r in rows:
        if r["features_json"] is None:
            raise ValueError(f"Site {r['location_id']} has no {CANDIDATE_VERSION} derived features")
        extra = json.loads(r["features_json"])
        item = {
            "location_id": r["location_id"],
            "role": r["role"],
            "cv_fold": r["cv_fold"],
            "group_id": r["group_id"],
            "priority_rank": r["priority_rank"] if r["role"] in label_roles else None,
        }
        item.update({k: r[k] for k in BASE_FEATURES})
        item.update({k: extra[k] for k in EXTRA_NUM + EXTRA_CAT})
        result.append(item)
    db.close()
    return result


def matrix(rows):
    """Design matrix in contract order. Reads only the 19 whitelisted inputs."""
    return np.array(
        [[np.nan if r[k] is None else r[k] for k in NUMERIC] + [r[k] or "Unknown" for k in CATEGORICAL] for r in rows],
        dtype=object,
    )


def preprocessor():
    """Median imputation with missing indicators and one-hot categories. Fit on training rows only."""
    return ColumnTransformer(
        [
            (
                "num",
                SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
                list(range(len(NUMERIC))),
            ),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                list(range(len(NUMERIC), len(FEATURES))),
            ),
        ]
    )


def rederive(database):
    """Recompute the 11 derived inputs for every open site from the harmonized layer."""
    db = connect(database)
    sites = [
        r[0]
        for r in db.execute(
            "SELECT location_id FROM ml_features WHERE dataset_version=? ORDER BY location_id", (BASE_DATASET,)
        )
    ]
    extra, provenance = derive(db, sites)
    db.close()
    return extra, provenance


def ensure_candidates(database):
    """Create the `research_v1` derived inputs when a freshly built database lacks them."""
    db = connect(database)
    exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='ml_feature_candidates'").fetchone()
    count = (
        db.execute(
            "SELECT COUNT(*) FROM ml_feature_candidates WHERE candidate_version=?", (CANDIDATE_VERSION,)
        ).fetchone()[0]
        if exists
        else 0
    )
    db.close()
    if count:
        return False
    extra, provenance = rederive(database)
    with sqlite3.connect(database) as w:
        w.execute(
            "CREATE TABLE IF NOT EXISTS ml_feature_candidates(candidate_version TEXT,location_id TEXT,features_json TEXT NOT NULL,provenance_json TEXT NOT NULL,PRIMARY KEY(candidate_version,location_id))"
        )
        w.executemany(
            "INSERT INTO ml_feature_candidates VALUES(?,?,?,?)",
            [(CANDIDATE_VERSION, s, json.dumps(extra[s]), json.dumps(provenance[s])) for s in extra],
        )
    return True


__all__ = [
    "BASE_DATASET",
    "BASE_FEATURES",
    "CANDIDATE_VERSION",
    "CATEGORICAL",
    "CONTRACT_VERSION",
    "CUTOFF",
    "DERIVED_DEFINITIONS",
    "FEATURES",
    "FORBIDDEN",
    "LABELS",
    "NUMERIC",
    "RECENT_START",
    "SNAPSHOT",
    "connect",
    "ensure_candidates",
    "load",
    "matrix",
    "preprocessor",
    "rederive",
]
