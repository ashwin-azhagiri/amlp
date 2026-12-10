"""Check the 19-input `latest_v2` feature data before any training, then save its contract.

Reads official categories for development sites only. Held-out labels and all scores stay unread.
"""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import numpy as np
from sklearn.tree import DecisionTreeClassifier

if __package__:
    from . import features_v2 as fv
else:
    import features_v2 as fv

COHORT = "SELECT location_id FROM ml_features WHERE dataset_version='latest_v1'"


def independent_wells(db):
    """Per-API values grouped in SQL, a separate path from the Python grouping in `derive`."""
    rows = db.execute(f"""
        SELECT location_id, api10,
          COUNT(DISTINCT NULLIF(well_status,'')) n_status, MAX(NULLIF(well_status,'')) status,
          COUNT(DISTINCT NULLIF(status_date,'')) n_status_date, MAX(NULLIF(status_date,'')) status_date,
          COUNT(DISTINCT NULLIF(spud_date,'')) n_spud, MAX(NULLIF(spud_date,'')) spud_date,
          COUNT(DISTINCT CASE WHEN measured_depth>0 THEN measured_depth END) n_md, MAX(CASE WHEN measured_depth>0 THEN measured_depth END) md,
          COUNT(DISTINCT CASE WHEN ground_elevation>0 THEN ground_elevation END) n_elev, MAX(CASE WHEN ground_elevation>0 THEN ground_elevation END) elev
        FROM harm_well_observations
        WHERE snapshot_id=? AND api10 IS NOT NULL AND location_id IN ({COHORT})
        GROUP BY location_id, api10""", (fv.SNAPSHOT,)).fetchall()
    cutoff = date.fromisoformat(fv.CUTOFF)
    per_site = defaultdict(lambda: defaultdict(list))
    dropped = Counter()
    for r in rows:
        site = per_site[r['location_id']]
        site['apis'].append(r['api10'])
        if r['n_status'] == 1:
            site['status'].append(r['status'])
        elif r['n_status'] > 1:
            dropped['conflicting_status'] += 1
        if r['n_status_date'] == 1:
            days = (cutoff - date.fromisoformat(r['status_date'][:10])).days
            if days >= 0:
                site['status_age'].append(days)
            else:
                dropped['status_date_after_cutoff'] += 1
        if r['n_spud'] == 1:
            days = (cutoff - date.fromisoformat(r['spud_date'][:10])).days
            if days >= 0:
                site['age'].append(days / 365.25)
            else:
                dropped['spud_date_after_cutoff'] += 1
        if r['n_md'] == 1:
            site['md'].append(r['md'])
        if r['n_elev'] == 1:
            site['elev'].append(r['elev'])
    out = {}
    for loc, site in per_site.items():
        status = site['status']
        out[loc] = {
            'max_measured_depth': max(site['md']) if site['md'] else None,
            'median_well_age': float(np.median(site['age'])) if site['age'] else None,
            'median_ground_elevation': float(np.median(site['elev'])) if site['elev'] else None,
            'median_status_age_days': float(np.median(site['status_age'])) if site['status_age'] else None,
            **{f'fraction_status_{code}': (status.count(code) / len(status) if status else None) for code in ['PA', 'SI', 'PR']}}
    return out, dropped


def independent_documents(db):
    """Distinct-inspection counts aggregated in SQL."""
    ambiguous = "SELECT inspection_id FROM harm_site_well_links WHERE inspection_id IS NOT NULL GROUP BY inspection_id HAVING COUNT(DISTINCT location_id)>1"
    base = f"""
        FROM harm_inspection_children ch JOIN harm_inspections i USING(inspection_id)
        WHERE i.location_id IN ({COHORT})
          AND (ch.location_id IS NULL OR ch.location_id=i.location_id)
          AND i.inspection_date IS NOT NULL AND substr(i.inspection_date,1,10)<=:cutoff
          AND (ch.event_date IS NULL OR substr(ch.event_date,1,10)<=:cutoff)"""
    effective = "substr(CASE WHEN ch.event_date IS NULL OR ch.event_date='' THEN i.inspection_date ELSE ch.event_date END,1,10)"
    params = {'cutoff': fv.CUTOFF, 'recent': fv.RECENT_START}
    actions = dict(db.execute(f"""SELECT i.location_id, COUNT(DISTINCT ch.inspection_id) {base}
        AND ch.record_kind='correctiveactions' AND ch.corrective_action_raw IS NOT NULL AND ch.corrective_action_raw<>''
        AND {effective}>=:recent AND ch.inspection_id NOT IN ({ambiguous}) GROUP BY i.location_id""", params).fetchall())
    spills = dict(db.execute(f"""SELECT i.location_id, COUNT(DISTINCT ch.inspection_id) {base}
        AND ch.record_kind='spills' AND ch.inspection_id NOT IN ({ambiguous}) GROUP BY i.location_id""", params).fetchall())
    excluded = db.execute(f"""SELECT COUNT(*), COUNT(DISTINCT ch.inspection_id), COUNT(DISTINCT i.location_id) {base}
        AND ch.record_kind IN ('correctiveactions','spills') AND ch.inspection_id IN ({ambiguous})""", params).fetchone()
    after = db.execute(f"""SELECT COUNT(*) FROM harm_inspection_children ch JOIN harm_inspections i USING(inspection_id)
        WHERE i.location_id IN ({COHORT}) AND ch.record_kind IN ('correctiveactions','spills')
          AND (substr(i.inspection_date,1,10)>:cutoff OR substr(ch.event_date,1,10)>:cutoff)""", params).fetchone()[0]
    return actions, spills, {'child_rows': excluded[0], 'inspections': excluded[1], 'sites': excluded[2]}, after


def close(a, b):
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def single_feature_signal(rows):
    """Development-fold accuracy of a shallow tree on each input alone. A near-perfect value means a leak."""
    y = np.array([r['priority_rank'] for r in rows])
    folds = np.array([r['cv_fold'] for r in rows])
    result = {}
    for name in fv.FEATURES:
        if name in fv.NUMERIC:
            raw = np.array([np.nan if r[name] is None else r[name] for r in rows], dtype=float)
            X = np.column_stack([np.nan_to_num(raw, nan=-1.0), np.isnan(raw)])
        else:
            values = [r[name] or 'Unknown' for r in rows]
            levels = sorted(set(values))
            X = np.array([[v == level for level in levels] for v in values], dtype=float)
        scores = []
        for fold in range(3):
            train = folds != fold
            model = DecisionTreeClassifier(max_depth=4, min_samples_leaf=10, random_state=42).fit(X[train], y[train])
            scores.append(float(np.mean(model.predict(X[~train]) == y[~train])))
        result[name] = round(float(np.mean(scores)), 4)
    majority = float(np.mean([np.mean(y[folds == f] == Counter(y[folds != f]).most_common(1)[0][0]) for f in range(3)]))
    return result, round(majority, 4)


def verify(database='data/amlp.sqlite', output_dir='artifacts/archive/latest_v2', baseline_dir='artifacts/latest_v1'):
    out = Path(output_dir)
    baseline = Path(baseline_dir)
    created = fv.ensure_candidates(database)
    rows = fv.load(database, label_roles=['development'])
    db = fv.connect(database)
    failures, findings = [], []
    report = {'contract_version': fv.CONTRACT_VERSION, 'base_dataset': fv.BASE_DATASET, 'candidate_version': fv.CANDIDATE_VERSION,
              'snapshot_id': fv.SNAPSHOT, 'cutoff': fv.CUTOFF, 'derived_features_created_by_this_run': created,
              'labels_read': 'development categories only; no held-out labels and no scores'}

    def check(name, ok, detail=None):
        report.setdefault('checks', {})[name] = {'passed': bool(ok), **({'detail': detail} if detail is not None else {})}
        if not ok:
            failures.append(name)

    # 1. Join and cardinality.
    ids = [r['location_id'] for r in rows]
    roles = Counter(r['role'] or 'unranked' for r in rows)
    candidates = db.execute('SELECT COUNT(*), COUNT(DISTINCT location_id) FROM ml_feature_candidates WHERE candidate_version=?', (fv.CANDIDATE_VERSION,)).fetchone()
    orphan = db.execute(f"SELECT COUNT(*) FROM ml_feature_candidates WHERE candidate_version=? AND location_id NOT IN ({COHORT})", (fv.CANDIDATE_VERSION,)).fetchone()[0]
    check('one_row_per_open_site', len(ids) == len(set(ids)) == 2263 and tuple(candidates) == (2263, 2263) and orphan == 0,
          {'joined_rows': len(ids), 'candidate_rows': candidates[0], 'candidate_rows_outside_cohort': orphan})
    check('split_sizes', roles == {'development': 1800, 'test': 450, 'unranked': 13}, dict(roles))
    targets = db.execute("SELECT COUNT(*) FROM ml_targets WHERE dataset_version='latest_v1'").fetchone()[0]
    check('labeled_sites', targets == 2250 == roles['development'] + roles['test'], {'targets': targets})

    # 2. Labels and splits match the baseline artifacts.
    qa = json.loads((baseline / 'qa.json').read_text())
    dev = [r for r in rows if r['role'] == 'development']
    dev_classes = Counter(r['priority_rank'] for r in dev)
    check('development_classes_match_baseline', dict(dev_classes) == qa['partitions']['development']['classes'], dict(dev_classes))
    folds = {str(f): dict(Counter(r['priority_rank'] for r in dev if r['cv_fold'] == f)) for f in range(3)}
    check('development_folds_match_baseline', folds == qa['development_folds'], folds)
    with (baseline / 'test_predictions.csv').open() as file:
        baseline_test = {r['location_id'] for r in csv.DictReader(file)}
    test_ids = {r['location_id'] for r in rows if r['role'] == 'test'}
    check('test_sites_match_baseline_predictions', test_ids == baseline_test, {'stored': len(test_ids), 'baseline_file': len(baseline_test)})
    dev_groups = {r['group_id'] for r in dev}
    test_groups = {r['group_id'] for r in rows if r['role'] == 'test'}
    check('no_group_in_both_partitions', dev_groups.isdisjoint(test_groups))
    check('held_out_labels_not_loaded', all(r['priority_rank'] is None for r in rows if r['role'] != 'development'))
    registry = db.execute("SELECT build_status FROM ml_dataset_registry WHERE dataset_version='latest_v1'").fetchone()[0]
    check('base_dataset_frozen', registry == 'frozen', registry)

    # 3. Stored derived values reproduce, by the original code and by an independent SQL path.
    stored = {r['location_id']: {k: r[k] for k in fv.DERIVED_DEFINITIONS} for r in rows}
    again, _ = fv.rederive(database)
    mismatch = sum(not close(stored[s][k], again[s][k]) for s in stored for k in fv.DERIVED_DEFINITIONS)
    check('stored_values_reproduce_with_original_code', mismatch == 0, {'mismatched_values': mismatch})
    wells, dropped = independent_wells(db)
    actions, spills, ambiguous_children, after_cutoff = independent_documents(db)
    snapshot = {r['location_id']: r for r in db.execute(f"SELECT * FROM harm_site_snapshots WHERE snapshot_id=? AND location_id IN ({COHORT})", (fv.SNAPSHOT,))}
    base = {r['location_id']: r for r in rows}
    independent = Counter()
    for s in stored:
        expected = dict.fromkeys(fv.DERIVED_DEFINITIONS)
        expected.update(wells.get(s, {}))
        expected['source_total_wells'] = snapshot[s]['total_wells'] if s in snapshot else None
        expected['basin'] = snapshot[s]['basin'] if s in snapshot else None
        if base[s]['inspection_recency_days'] is not None:
            expected['corrective_action_documents_3y'] = actions.get(s, 0)
            expected['spill_documents_all_history'] = spills.get(s, 0)
        for k in fv.DERIVED_DEFINITIONS:
            if not close(stored[s][k], expected[k]):
                independent[k] += 1
    check('stored_values_match_independent_sql', not independent, dict(independent))

    # 4. Leakage and cutoff.
    check('no_forbidden_inputs', not set(fv.FEATURES) & fv.FORBIDDEN and len(fv.FEATURES) == len(set(fv.FEATURES)) == 19, fv.FEATURES)
    X = fv.matrix(rows)
    check('matrix_shape', X.shape == (2263, 19), list(X.shape))
    signal, majority = single_feature_signal(dev)
    strongest = max(signal.values())
    check('no_single_input_reveals_the_label', strongest < 0.9, {'strongest_single_input_accuracy': strongest})
    report['single_input_development_accuracy'] = {'majority_baseline': majority, **dict(sorted(signal.items(), key=lambda kv: -kv[1]))}
    report['cutoff'] = {'well_values_dropped': dict(dropped), 'inspection_child_rows_after_cutoff_excluded': after_cutoff}
    latest_status = db.execute(f"SELECT MAX(substr(status_date,1,10)) FROM harm_well_observations WHERE snapshot_id=? AND location_id IN ({COHORT}) AND substr(status_date,1,10)<=?", (fv.SNAPSHOT, fv.CUTOFF)).fetchone()[0]
    report['cutoff']['latest_status_date_used'] = latest_status
    check('no_value_from_after_cutoff', all(v is None or v >= 0 for r in rows for v in [r['median_status_age_days'], r['median_well_age']]))

    # 5. Value ranges and consistency with the base inputs.
    ranges, bad = {}, Counter()
    for k in fv.NUMERIC:
        values = [r[k] for r in rows if r[k] is not None]
        ranges[k] = {'present': len(values), 'minimum': min(values), 'maximum': max(values)}
        if any(not np.isfinite(v) for v in values):
            bad[k + '_nonfinite'] += 1
    for r in rows:
        for k in ['fraction_status_PA', 'fraction_status_SI', 'fraction_status_PR']:
            if r[k] is not None and not 0 <= r[k] <= 1:
                bad['fraction_out_of_range'] += 1
        if r['fraction_status_PA'] is not None and r['fraction_status_PA'] + r['fraction_status_SI'] + r['fraction_status_PR'] > 1 + 1e-9:
            bad['fractions_sum_over_one'] += 1
        for k in ['source_total_wells', 'corrective_action_documents_3y', 'spill_documents_all_history']:
            if r[k] is not None and (r[k] < 0 or int(r[k]) != r[k]):
                bad[k + '_not_a_count'] += 1
        for k in ['max_measured_depth', 'median_ground_elevation']:
            if r[k] is not None and r[k] <= 0:
                bad[k + '_not_positive'] += 1
    check('values_in_valid_ranges', not bad, dict(bad))
    report['numeric_ranges'] = ranges
    consistency = Counter()
    for r in rows:
        if r['max_measured_depth'] is not None and r['median_measured_depth'] is not None and r['max_measured_depth'] < r['median_measured_depth'] - 1e-9:
            consistency['max_depth_below_median_depth'] += 1
        if r['median_well_age'] is not None and r['oldest_well_age'] is not None and r['median_well_age'] > r['oldest_well_age'] + 1e-9:
            consistency['median_age_above_oldest_age'] += 1
        if r['source_total_wells'] is not None and r['remaining_wells'] is not None and r['remaining_wells'] > r['source_total_wells']:
            consistency['remaining_above_total'] += 1
    check('consistent_with_base_inputs', not consistency, dict(consistency))
    report['source_total_wells'] = {'zero': sum(r['source_total_wells'] == 0 for r in rows),
                                    'below_linked_well_count': sum(r['linked_well_count'] is not None and r['linked_well_count'] > r['source_total_wells'] for r in rows)}

    # 6. Missing values.
    present = lambda group, k: sum(r[k] is not None for r in group)
    groups = {'all': rows, 'development': dev, 'test': [r for r in rows if r['role'] == 'test'], 'unranked': [r for r in rows if r['role'] is None]}
    report['missing'] = {k: {name: len(group) - present(group, k) for name, group in groups.items()} for k in fv.FEATURES}
    report['missing_by_development_class'] = {k: {c: sum(r[k] is None for r in dev if r['priority_rank'] == c) for c in fv.LABELS} for k in fv.FEATURES}
    saved = json.loads(Path('artifacts/improvement_research/development_results.json').read_text())['coverage'] if Path('artifacts/improvement_research/development_results.json').exists() else None
    if saved:
        check('coverage_matches_exploratory_run', all(present(rows, k) == n for k, n in saved.items()), {k: present(rows, k) for k in saved})
    rates = {k: (report['missing'][k]['development'] / 1800, report['missing'][k]['test'] / 450) for k in fv.FEATURES}
    check('missingness_similar_in_development_and_test', all(abs(a - b) < 0.05 for a, b in rates.values()),
          {k: [round(a, 4), round(b, 4)] for k, (a, b) in rates.items() if abs(a - b) >= 0.02})
    all_missing = sum(all(r[k] is None for k in fv.NUMERIC if k not in ('remaining_wells', 'source_total_wells')) for r in rows)
    report['sites_with_only_site_level_inputs'] = all_missing

    # 7. Ambiguous links.
    api_sites = defaultdict(set)
    for r in db.execute("SELECT api10, location_id FROM harm_well_observations WHERE snapshot_id=? AND api10 IS NOT NULL AND location_id IS NOT NULL", (fv.SNAPSHOT,)):
        api_sites[r[0]].add(r[1])
    for r in db.execute("SELECT api10, location_id FROM harm_site_well_links WHERE snapshot_id=? AND evidence_kind='current_gis_location'", (fv.SNAPSHOT,)):
        api_sites[r[0]].add(r[1])
    cohort = set(ids)
    shared = {a: s for a, s in api_sites.items() if len(s) > 1 and s & cohort}
    report['ambiguous_links'] = {'well_apis_linked_to_more_than_one_site': len(shared),
                                 'cohort_sites_affected': len(set().union(*shared.values()) & cohort) if shared else 0,
                                 'inspection_children_excluded_as_ambiguous': ambiguous_children,
                                 'inspection_documents_linked_to_more_than_one_site': db.execute("SELECT COUNT(*) FROM (SELECT inspection_id FROM harm_site_well_links WHERE inspection_id IS NOT NULL GROUP BY inspection_id HAVING COUNT(DISTINCT location_id)>1)").fetchone()[0]}
    check('no_well_shared_between_sites', not shared, report['ambiguous_links']['well_apis_linked_to_more_than_one_site'])

    # Findings that do not block training but belong in the write-up.
    findings.append('fraction_status_PA/SI/PR, median_status_age_days, remaining_wells and source_total_wells describe how far cleanup has progressed. '
                    'They are current-state inputs, valid for sites already in the inventory, and would not exist for a site that has just entered it.')
    findings.append(f"source_total_wells is the program's published site count, not a physical well count. It is zero at {report['source_total_wells']['zero']} sites and "
                    f"below the linked GIS well count at {report['source_total_wells']['below_linked_well_count']} sites.")
    findings.append('basin is geographic. It can capture regional practice and does not show the model transfers to other regions.')
    findings.append('Action and spill counts are counts of recorded documents. NULL means no known inspection history; zero means history with no such record.')
    findings.append('Inspection export receipt dates are unknown, so an event date before the cutoff does not prove the record was available when the category was assigned.')
    report['findings'] = findings
    report['failures'] = failures

    digest = hashlib.sha256(json.dumps([[r['location_id']] + [r[k] for k in fv.FEATURES] for r in rows], sort_keys=True).encode()).hexdigest()
    registry_row = db.execute("SELECT feature_definition_json FROM ml_dataset_registry WHERE dataset_version='latest_v1'").fetchone()[0]
    base_definitions = json.loads(registry_row)['features']
    contract = {'contract_version': fv.CONTRACT_VERSION, 'feature_order': fv.FEATURES, 'numeric': fv.NUMERIC, 'categorical': fv.CATEGORICAL,
                'missing_values': 'numeric NULL stays missing; categorical NULL becomes Unknown',
                'lineage': {'cohort_labels_splits': f'ml_features, ml_targets, ml_splits at dataset_version {fv.BASE_DATASET}',
                            'derived_inputs': f'ml_feature_candidates at candidate_version {fv.CANDIDATE_VERSION}, built by scripts/explore_ml_improvements.py derive()',
                            'snapshot_id': fv.SNAPSHOT, 'cutoff': fv.CUTOFF, 'recent_window_start': fv.RECENT_START},
                'definitions': {**{k: base_definitions[k] for k in fv.BASE_FEATURES}, **fv.DERIVED_DEFINITIONS},
                'sites': 2263, 'feature_values_sha256': digest, 'verified': not failures}
    db.close()
    out.mkdir(parents=True, exist_ok=True)
    (out / 'feature_qa.json').write_text(json.dumps(report, indent=2) + '\n')
    if not failures:
        (out / 'feature_contract.json').write_text(json.dumps(contract, indent=2) + '\n')
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--database', default='data/amlp.sqlite')
    p.add_argument('--output-dir', default='artifacts/archive/latest_v2')
    a = p.parse_args()
    result = verify(a.database, a.output_dir)
    for name, item in result['checks'].items():
        print(('PASS ' if item['passed'] else 'FAIL ') + name + (f"  {json.dumps(item['detail'])[:160]}" if not item['passed'] and 'detail' in item else ''))
    p.exit(1 if result['failures'] else 0, f"{len(result['failures'])} failed of {len(result['checks'])} checks\n")
