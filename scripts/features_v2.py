"""The 19-input feature contract `latest_v2`: the eight `latest_v1` inputs plus 11 derived inputs.

Cohort, labels and splits are the stored `latest_v1` ones. The derived values live in
`ml_feature_candidates` under `research_v1`. Labels are loaded only for the roles asked for,
so development-only code cannot read held-out labels by accident.
"""

import json
import sqlite3
from collections import defaultdict
from datetime import date
from statistics import median

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder

if __package__:
    from .train_ml import FEATURES as BASE_FEATURES, LABELS
else:
    from train_ml import FEATURES as BASE_FEATURES, LABELS

# The 11 derived inputs, computed from the harmonized well and inspection tables.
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
    for site, rs in wells.items():
        grouped = defaultdict(list)
        for r in rs:
            grouped[r["api10"]].append(r)
        md = []
        ages = []
        elev = []
        statuses = []
        status_ages = []
        for observations in grouped.values():
            vals = {r["well_status"] for r in observations if r["well_status"]}
            if len(vals) == 1:
                statuses.append(next(iter(vals)))
            dates = {r["status_date"] for r in observations if r["status_date"]}
            if len(dates) == 1:
                age = (date(2026, 11, 8) - date.fromisoformat(next(iter(dates))[:10])).days
                if age >= 0:
                    status_ages.append(age)
            for key, dest in [("measured_depth", md), ("ground_elevation", elev)]:
                vals = {r[key] for r in observations if r[key] is not None and r[key] > 0}
                if len(vals) == 1:
                    dest.extend(vals)
            ds = {r["spud_date"] for r in observations if r["spud_date"]}
            if len(ds) == 1:
                d = date.fromisoformat(next(iter(ds))[:10])
                age = (date(2026, 11, 8) - d).days / 365.25
                if age >= 0:
                    ages.append(age)
        extra[site].update(
            max_measured_depth=max(md) if md else None,
            median_well_age=median(ages) if ages else None,
            median_ground_elevation=median(elev) if elev else None,
        )
        for code in ["PA", "SI", "PR"]:
            extra[site]["fraction_status_" + code] = statuses.count(code) / len(statuses) if statuses else None
        extra[site]["median_status_age_days"] = median(status_ages) if status_ages else None
        provenance[site]["well_observation_ids"] = [r["observation_id"] for r in rs]
    # Same parent/site/cutoff rules as the baseline, explicit conflicting child sites excluded.
    ambiguous = {
        r[0]
        for r in c.execute(
            "select inspection_id from harm_site_well_links where inspection_id is not null group by inspection_id having count(distinct location_id)>1"
        )
    }
    children = c.execute("""SELECT ch.*,i.location_id AS parent_site,i.inspection_date AS parent_date
      FROM harm_inspection_children ch JOIN harm_inspections i USING(inspection_id)
      JOIN ml_features f ON f.location_id=i.location_id AND f.dataset_version='latest_v1'
      WHERE ch.record_kind IN ('correctiveactions','spills','reclamations')
      AND (ch.location_id IS NULL OR ch.location_id=i.location_id)
      AND i.inspection_date IS NOT NULL AND substr(i.inspection_date,1,10)<='2026-11-08'
      AND (ch.event_date IS NULL OR substr(ch.event_date,1,10)<='2026-11-08')
""")
    actions = defaultdict(set)
    spills = defaultdict(set)
    latest = {}
    known = set()
    for r in children:
        if r["inspection_id"] in ambiguous:
            continue
        s = r["parent_site"]
        known.add(s)
        d = (r["event_date"] or r["parent_date"])[:10]
        key = [r["source_id"], r["raw_table"], r["raw_row_number"]]
        if r["record_kind"] == "correctiveactions" and d >= "2023-11-08" and r["corrective_action_raw"]:
            actions[s].add(r["inspection_id"])
            provenance[s]["inspection_child_raw_keys"].append(key)
        if r["record_kind"] == "spills":
            spills[s].add(r["inspection_id"])
            provenance[s]["inspection_child_raw_keys"].append(key)
        if r["record_kind"] == "reclamations":
            previous = latest.get(s)
            order = (d, r["inspection_id"], r["raw_row_number"])
            if previous is None or order > previous[0]:
                latest[s] = (order, key)
    for s in sites:
        # Zero is only absence in the supplied extract with known inspection history.
        has_history = (
            c.execute(
                "select inspection_recency_days from ml_features where dataset_version='latest_v1' and location_id=?",
                (s,),
            ).fetchone()[0]
            is not None
        )
        extra[s]["corrective_action_documents_3y"] = len(actions[s]) if has_history else None
        extra[s]["spill_documents_all_history"] = len(spills[s]) if has_history else None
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
# Anything that is, or is computed from, the official priority must never be an input.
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
