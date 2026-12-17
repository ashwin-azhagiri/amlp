"""Build the model-ready tables: eight base features per open site, official score and
category targets, and the stored split of the 2,250 labeled sites into 1,800 development
sites (three folds) and 450 held out. Raw and harmonized rows are not changed."""

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
import json
import math
from pathlib import Path
import re
import sqlite3
from statistics import median

import numpy as np
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold

SNAPSHOT = "gis_2026_11_08"
CUTOFF = date(2026, 11, 8)
RECENT_START = date(2023, 11, 8)
NUMERIC_FEATURES = [
    "remaining_wells",
    "linked_well_count",
    "oldest_well_age",
    "median_measured_depth",
    "median_vertical_depth",
    "inspection_recency_days",
    "recent_inspection_count",
]
CATEGORICAL_FEATURES = ["predominant_well_class"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES


def band(score):
    return "Low" if score < 45 else "Medium" if score < 65 else "High"


def parse_date(value):
    try:
        return date.fromisoformat(value[:10]) if value else None
    except (TypeError, ValueError):
        return None


def positive(value):
    return value if value is not None and math.isfinite(value) and value > 0 else None


def unique_value(rows, key):
    """Conflicting nonmissing source observations stay unresolved."""
    values = {r[key] for r in rows if r[key] is not None and r[key] != ""}
    return next(iter(values)) if len(values) == 1 else None


def summarize_wells(rows):
    by_api = defaultdict(list)
    for row in rows:
        by_api[row["api10"]].append(row)
    ages, depths, verticals, classes = [], [], [], []
    flags = Counter()
    for observations in by_api.values():
        for field in ["spud_date", "measured_depth", "vertical_depth", "well_class"]:
            if len({r[field] for r in observations if r[field] is not None}) > 1:
                flags["conflicting_" + field] += 1
        spud = parse_date(unique_value(observations, "spud_date"))
        if spud and spud <= CUTOFF:
            ages.append((CUTOFF - spud).days / 365.25)
        elif spud:
            flags["future_spud_date"] += 1
        md = positive(unique_value(observations, "measured_depth"))
        tvd = positive(unique_value(observations, "vertical_depth"))
        if tvd is not None and md is not None and tvd > md:
            flags["vertical_exceeds_measured"] += 1
            tvd = None
        for field, val in [("measured_depth", md), ("vertical_depth", tvd)]:
            raw = unique_value(observations, field)
            if raw is not None and val is None:
                flags["invalid_" + field] += 1
        if md is not None:
            depths.append(md)
        if tvd is not None:
            verticals.append(tvd)
        kind = unique_value(observations, "well_class")
        if kind:
            classes.append(kind.strip().upper())
    counts = Counter(classes)
    modes = [k for k, n in counts.items() if n == max(counts.values())] if counts else []
    return {
        "linked_well_count": len(by_api) if by_api else None,
        "oldest_well_age": max(ages) if ages else None,
        "median_measured_depth": median(depths) if depths else None,
        "median_vertical_depth": median(verticals) if verticals else None,
        "predominant_well_class": modes[0] if len(modes) == 1 else "Mixed" if modes else None,
    }, flags


def inspection_features(rows):
    dated = [(r, parse_date(r["inspection_date"])) for r in rows]
    eligible = [(r, d) for r, d in dated if d and d <= CUTOFF]
    if not eligible:
        return {"inspection_recency_days": None, "recent_inspection_count": None}, []
    return {
        "inspection_recency_days": (CUTOFF - max(d for _, d in eligible)).days,
        "recent_inspection_count": len({r["inspection_id"] for r, d in eligible if d >= RECENT_START}),
    }, [r["inspection_id"] for r, _ in eligible]


def component_groups(sites, api_sites):
    parent = {s: s for s in sites}

    def find(s):
        while parent[s] != s:
            parent[s] = parent[parent[s]]
            s = parent[s]
        return s

    for locations in api_sites.values():
        locations = sorted(set(locations).intersection(parent))
        for loc in locations[1:]:
            a, b = find(locations[0]), find(loc)
            parent[max(a, b)] = min(a, b)
    return [find(s) for s in sites]


def make_splits(sites, labels, groups):
    sites, labels, groups = np.array(sites), np.array(labels), np.array(groups)
    grouped = len(set(groups)) < len(groups)
    outer = (
        StratifiedGroupKFold(5, shuffle=True, random_state=42)
        if grouped
        else StratifiedKFold(5, shuffle=True, random_state=42)
    )
    dev, test = next(outer.split(sites, labels, groups if grouped else None))
    inner = (
        StratifiedGroupKFold(3, shuffle=True, random_state=42)
        if grouped
        else StratifiedKFold(3, shuffle=True, random_state=42)
    )
    rows = {int(i): ("test", None, str(groups[i])) for i in test}
    for fold, (train, valid) in enumerate(inner.split(sites[dev], labels[dev], groups[dev] if grouped else None)):
        assert not set(groups[dev[train]]).intersection(groups[dev[valid]])
        for i in dev[valid]:
            rows[int(i)] = ("development", fold, str(groups[i]))
    assert not set(groups[dev]).intersection(groups[test])
    assert len(rows) == len(sites)
    return [rows[i] for i in range(len(sites))]


def dictionary():
    return {
        "snapshot_id": SNAPSHOT,
        "cutoff": CUTOFF.isoformat(),
        "recent_start": RECENT_START.isoformat(),
        "features": {
            "remaining_wells": {
                "source": "harm_site_snapshots.remaining_wells",
                "units": "count",
                "aggregation": "source site count; invalid values NULL",
            },
            "linked_well_count": {
                "source": "harm_well_observations current GIS",
                "units": "count",
                "aggregation": "distinct unambiguously attributed API10; no matching evidence NULL",
            },
            "oldest_well_age": {
                "source": "current GIS spud_date",
                "units": "years",
                "aggregation": "maximum valid age; days/365.25",
            },
            "median_measured_depth": {
                "source": "current GIS measured_depth / Max_MD",
                "units": "feet",
                "aggregation": "median per unique API; conflicting values NULL",
            },
            "median_vertical_depth": {
                "source": "current GIS vertical_depth / Max_TVD",
                "units": "feet",
                "aggregation": "median per unique API; paired TVD>MD NULL",
            },
            "predominant_well_class": {
                "source": "current GIS well_class",
                "units": "categorical",
                "aggregation": "mode of unique APIs; ties Mixed",
            },
            "inspection_recency_days": {
                "source": "harm_inspections inspection_date and direct location_id",
                "units": "days",
                "aggregation": "cutoff minus latest eligible date; no known history NULL",
            },
            "recent_inspection_count": {
                "source": "harm_inspections inspection_id and direct location_id",
                "units": "count",
                "aggregation": "distinct documents in 3-year window; zero only with older known history, otherwise NULL",
            },
        },
        "unit_evidence": "docs/orphaned_well_feasibility.md:33 records well GIS metadata depth units as feet; physical well class retained as source category",
        "unit_evidence_limitation": "Current WELLS_SHP.ZIP contains no XML metadata; feet follows the prior documented official-schema audit, not a newly retained unit annotation.",
        "optional_features": "Corrective-action and spill interpretation omitted from first build, as permitted by PLAN.",
        "limitation": "Inspection export availability/version dates unknown; event cutoff is not proof of pre-ranking knowledge. Current scores have unknown assignment date.",
    }


def build_dataset(database="data/amlp.sqlite", version="latest_v1", output_dir="artifacts/latest_v1"):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", version):
        raise ValueError("Invalid dataset version")
    out = Path(output_dir)
    if any((out / name).exists() for name in ["qa.json", "feature_dictionary.json"]):
        raise ValueError("Dataset output files already exist; choose a new output directory")
    conn = sqlite3.connect(database)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    if conn.execute("SELECT 1 FROM ml_dataset_registry WHERE dataset_version=?", (version,)).fetchone():
        raise ValueError("Dataset version already exists; choose a new version")
    cohort = list(conn.execute("SELECT * FROM research_current_open_sites ORDER BY location_id"))
    sites = {r["location_id"] for r in cohort}
    targets = [r for r in cohort if r["priority_rank"] in ("Low", "Medium", "High")]
    counts = Counter(r["priority_rank"] for r in targets)
    if len(cohort) != 2263 or counts != {"Low": 758, "Medium": 983, "High": 509}:
        raise ValueError("Current cohort does not match the frozen source-count contract")
    for r in targets:
        if (
            r["priority_score"] is None
            or not 0 <= r["priority_score"] <= 100
            or band(r["priority_score"]) != r["priority_rank"]
        ):
            raise ValueError("Misaligned or invalid target")
    observations = list(
        conn.execute(
            "SELECT * FROM harm_well_observations WHERE snapshot_id=? AND api10 IS NOT NULL AND location_id IS NOT NULL",
            (SNAPSHOT,),
        )
    )
    api_sites = defaultdict(set)
    for r in observations:
        api_sites[r["api10"]].add(r["location_id"])
    # Include all current link evidence in grouping and ambiguity checks.
    for r in conn.execute(
        "SELECT api10,location_id FROM harm_site_well_links WHERE snapshot_id=? AND evidence_kind='current_gis_location'",
        (SNAPSHOT,),
    ):
        api_sites[r["api10"]].add(r["location_id"])
    wells = defaultdict(list)
    excluded = Counter()
    for r in observations:
        if r["location_id"] not in sites:
            continue
        if len(api_sites[r["api10"]]) != 1:
            excluded["ambiguous_well_observations"] += 1
            continue
        wells[r["location_id"]].append(r)
    ambiguous_docs = {
        r[0]
        for r in conn.execute(
            "SELECT inspection_id FROM harm_site_well_links WHERE evidence_kind='dated_inspection' AND inspection_id IS NOT NULL GROUP BY inspection_id HAVING COUNT(DISTINCT location_id)>1"
        )
    }
    inspections = defaultdict(list)
    for r in conn.execute("SELECT * FROM harm_inspections"):
        if r["location_id"] in sites:
            if r["inspection_id"] in ambiguous_docs:
                excluded["ambiguous_inspection_documents"] += 1
            else:
                inspections[r["location_id"]].append(r)
    features = []
    flags_total = Counter()
    for r in cohort:
        loc = r["location_id"]
        fields, flags = summarize_wells(wells[loc])
        history, inspection_ids = inspection_features(inspections[loc])
        fields.update(history)
        remaining = r["remaining_wells"]
        if remaining is not None and (
            remaining < 0
            or int(remaining) != remaining
            or (r["total_wells"] is not None and remaining > r["total_wells"])
        ):
            remaining = None
            flags["invalid_remaining_count"] += 1
        fields["remaining_wells"] = remaining
        flags_total.update(flags)
        provenance = {
            "well_observation_ids": [w["observation_id"] for w in wells[loc]],
            "inspection_ids": inspection_ids,
            "site_snapshot": SNAPSHOT,
            "source_site_counts": {"remaining_wells": r["remaining_wells"], "total_wells": r["total_wells"]},
        }
        features.append((version, loc, *[fields[f] for f in FEATURES], json.dumps(provenance), json.dumps(dict(flags))))
    target_sites = [r["location_id"] for r in targets]
    labels = [r["priority_rank"] for r in targets]
    groups = component_groups(target_sites, api_sites)
    splits = make_splits(target_sites, labels, groups)
    qa = {
        "dataset_version": version,
        "features_count": len(features),
        "target_count": len(targets),
        "unranked_prediction_only": len(cohort) - len(targets),
        "classes": dict(counts),
        "excluded": dict(excluded),
        "quality_flags": dict(flags_total),
        "group_count": len(set(groups)),
        "shared_groups": len(groups) - len(set(groups)),
        "split_group_overlap": 0,
        "partitions": {},
        "missingness_by_class": {},
    }
    for role in ["development", "test"]:
        idx = [i for i, x in enumerate(splits) if x[0] == role]
        qa["partitions"][role] = {"count": len(idx), "classes": dict(Counter(labels[i] for i in idx))}
    qa["development_folds"] = {
        str(k): dict(Counter(labels[i] for i, x in enumerate(splits) if x[1] == k)) for k in range(3)
    }
    lookup = {x[1]: dict(zip(FEATURES, x[2 : 2 + len(FEATURES)])) for x in features}
    for rank in counts:
        subset = [lookup[r["location_id"]] for r in targets if r["priority_rank"] == rank]
        qa["missingness_by_class"][rank] = {f: sum(x[f] is None for x in subset) for f in FEATURES}
    qa["physical_ranges"] = {
        f: {
            "minimum": min(v) if v else None,
            "maximum": max(v) if v else None,
            "over_50000_feet_review": sum(x > 50000 for x in v) if "depth" in f else None,
        }
        for f in ["oldest_well_age", "median_measured_depth", "median_vertical_depth"]
        for v in [[lookup[r["location_id"]][f] for r in targets if lookup[r["location_id"]][f] is not None]]
    }
    qa["without_remaining_wells"] = dict(Counter(r["priority_rank"] for r in targets if r["remaining_wells"] == 0))
    qa["all_physical_missing"] = sum(
        all(
            lookup[r["location_id"]][f] is None
            for f in ["oldest_well_age", "median_measured_depth", "median_vertical_depth", "predominant_well_class"]
        )
        for r in targets
    )
    definitions = dictionary()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS ml_features(dataset_version TEXT NOT NULL REFERENCES ml_dataset_registry,location_id TEXT NOT NULL REFERENCES harm_sites,"
            + ",".join(f + " REAL" for f in NUMERIC_FEATURES)
            + ",predominant_well_class TEXT,provenance_json TEXT NOT NULL,quality_flags TEXT NOT NULL,PRIMARY KEY(dataset_version,location_id))"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS ml_targets(dataset_version TEXT NOT NULL REFERENCES ml_dataset_registry,location_id TEXT NOT NULL REFERENCES harm_sites,snapshot_id TEXT NOT NULL,priority_score REAL NOT NULL CHECK(priority_score BETWEEN 0 AND 100),priority_rank TEXT NOT NULL CHECK(priority_rank IN ('Low','Medium','High')),source_id TEXT NOT NULL,raw_table TEXT NOT NULL,raw_row_numbers_json TEXT NOT NULL,PRIMARY KEY(dataset_version,location_id))"
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS ml_splits(dataset_version TEXT NOT NULL,location_id TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('development','test')),cv_fold INTEGER,group_id TEXT NOT NULL,PRIMARY KEY(dataset_version,location_id),FOREIGN KEY(dataset_version,location_id) REFERENCES ml_targets(dataset_version,location_id),CHECK((role='test' AND cv_fold IS NULL) OR (role='development' AND cv_fold BETWEEN 0 AND 2)))"
        )
        conn.execute(
            "INSERT INTO ml_dataset_registry VALUES(?,?,?,?,?,?,?,?)",
            (
                version,
                "draft",
                json.dumps([SNAPSHOT, "inspections_supplied"]),
                json.dumps({"view": "research_current_open_sites", "scored_sites": 2250}),
                json.dumps(definitions),
                json.dumps({"score": "priority_score", "rank": "priority_rank", "bands": [45, 65]}),
                json.dumps({"seed": 42, "test_fraction": 0.2, "validation_folds": 3, "shared_api_grouping": True}),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.executemany("INSERT INTO ml_features VALUES(" + ",".join("?" for _ in range(12)) + ")", features)
        target_rows = []
        for r in targets:
            label = conn.execute(
                "SELECT * FROM harm_site_labels WHERE snapshot_id=? AND location_id=?", (SNAPSHOT, r["location_id"])
            ).fetchone()
            target_rows.append(
                (
                    version,
                    r["location_id"],
                    SNAPSHOT,
                    r["priority_score"],
                    r["priority_rank"],
                    label["source_id"],
                    label["raw_table"],
                    label["raw_row_numbers_json"],
                )
            )
        conn.executemany("INSERT INTO ml_targets VALUES(?,?,?,?,?,?,?,?)", target_rows)
        conn.executemany(
            "INSERT INTO ml_splits VALUES(?,?,?,?,?)", [(version, loc, *s) for loc, s in zip(target_sites, splits)]
        )
        assert (
            conn.execute(
                "SELECT COUNT(*) FROM ml_targets t JOIN ml_features f USING(dataset_version,location_id) JOIN ml_splits s USING(dataset_version,location_id) WHERE t.dataset_version=?",
                (version,),
            ).fetchone()[0]
            == 2250
        )
        conn.execute("UPDATE ml_dataset_registry SET build_status='frozen' WHERE dataset_version=?", (version,))
        conn.execute("UPDATE meta_pipeline_state SET value='features_ready' WHERE key='ml'")
        out.mkdir(parents=True, exist_ok=True)
        for name, obj in [("qa.json", qa), ("feature_dictionary.json", definitions)]:
            (out / name).write_text(json.dumps(obj, indent=2) + "\n")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return qa


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--database", default="data/amlp.sqlite")
    p.add_argument("--version", default="latest_v1")
    p.add_argument("--output-dir", default="artifacts/latest_v1")
    args = p.parse_args()
    print(json.dumps(build_dataset(args.database, args.version, args.output_dir), indent=2))
