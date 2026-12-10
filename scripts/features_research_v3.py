"""Candidate inputs `research_v3`: inspection findings.

Inspection records carry a result code per item: S satisfactory, U unsatisfactory, V violation.
Stormwater records also carry a control-measure status: P, I inadequate, F failed. These map onto
the state's stormwater and surface-equipment scoring factors. Same snapshot, cutoff and site
attribution rules as the earlier candidates. A site without inspection history gets NULL, and a
site with history and no adverse finding gets zero.
"""
import json
import sqlite3
from collections import defaultdict
from datetime import date

if __package__:
    from . import features_v2 as fv
    from . import features_v3 as f3
else:
    import features_v2 as fv
    import features_v3 as f3

CANDIDATE_VERSION = 'research_v3'
ADVERSE = ('U', 'V')
KINDS = {'locations': 'location', 'stormwaters': 'stormwater', 'tankberms': 'tank_berm', 'pits': 'pit', 'wellidles': 'idle_well'}
BLOCKS = {
    'F13_findings_by_kind': [f'adverse_{name}_documents' for name in KINDS.values()],
    'F14_findings_summary': ['adverse_documents', 'adverse_document_share', 'violation_documents',
                             'days_since_last_adverse_finding', 'stormwater_control_inadequate_documents'],
}
FEATURES = [k for block in BLOCKS.values() for k in block]
DEFINITIONS = {
    **{f'adverse_{name}_documents': f'Distinct inspections up to the cutoff with an unsatisfactory or violation {name.replace("_", " ")} item.'
       for name in KINDS.values()},
    'adverse_documents': 'Distinct inspections up to the cutoff with any unsatisfactory or violation item of the five kinds.',
    'adverse_document_share': 'adverse_documents divided by all inspections of the site up to the cutoff.',
    'violation_documents': 'Distinct inspections up to the cutoff with any violation item of the five kinds.',
    'days_since_last_adverse_finding': 'Days from the latest unsatisfactory or violation item to the cutoff. NULL when there is none.',
    'stormwater_control_inadequate_documents': 'Distinct inspections up to the cutoff with a stormwater control measure marked inadequate or failed.',
}


def summarise(inspection_count, findings, cutoff):
    """Feature values for one site with inspection history.

    `findings` holds (kind, inspection_id, status, control, day) for adverse or inadequate items.
    """
    by_kind, adverse, violations, controls, latest = defaultdict(set), set(), set(), set(), None
    for kind, doc, status, control, day in findings:
        if status in ADVERSE:
            by_kind[kind].add(doc)
            adverse.add(doc)
            latest = day if latest is None else max(latest, day)
            if status == 'V':
                violations.add(doc)
        if kind == 'stormwaters' and control in ('I', 'F'):
            controls.add(doc)
    values = {f'adverse_{name}_documents': len(by_kind[kind]) for kind, name in KINDS.items()}
    values.update(adverse_documents=len(adverse), adverse_document_share=len(adverse) / inspection_count,
                  violation_documents=len(violations), stormwater_control_inadequate_documents=len(controls),
                  days_since_last_adverse_finding=(cutoff - date.fromisoformat(latest)).days if latest else None)
    return values


def derive(db):
    """Finding counts for every open site, keyed by Location ID."""
    cohort = f"SELECT location_id FROM ml_features WHERE dataset_version='{fv.BASE_DATASET}'"
    sites = [r[0] for r in db.execute(cohort + ' ORDER BY location_id')]
    inspections = dict(db.execute(f"""SELECT location_id, COUNT(DISTINCT inspection_id) FROM harm_inspections
        WHERE location_id IN ({cohort}) AND inspection_date IS NOT NULL AND substr(inspection_date,1,10)<=? GROUP BY location_id""", (fv.CUTOFF,)).fetchall())
    kinds = ','.join(f"'{k}'" for k in KINDS)
    findings = defaultdict(list)
    for r in db.execute(f"""SELECT i.location_id site, ch.record_kind kind, ch.inspection_id doc, ch.status_raw status, ch.bmp_status_raw control,
                                   substr(CASE WHEN ch.event_date IS NULL OR ch.event_date='' THEN i.inspection_date ELSE ch.event_date END,1,10) day
        FROM harm_inspection_children ch JOIN harm_inspections i USING(inspection_id)
        WHERE i.location_id IN ({cohort}) AND ch.record_kind IN ({kinds})
          AND (ch.location_id IS NULL OR ch.location_id=i.location_id)
          AND i.inspection_date IS NOT NULL AND substr(i.inspection_date,1,10)<=:cutoff
          AND (ch.event_date IS NULL OR substr(ch.event_date,1,10)<=:cutoff)
          AND (ch.status_raw IN ('U','V') OR ch.bmp_status_raw IN ('I','F'))""", {'cutoff': fv.CUTOFF}):
        findings[r['site']].append((r['kind'], r['doc'], r['status'], r['control'], r['day']))
    cutoff = date.fromisoformat(fv.CUTOFF)
    return {s: summarise(inspections[s], findings[s], cutoff) if s in inspections else dict.fromkeys(FEATURES) for s in sites}


def ensure(database):
    """Create the `research_v3` candidates when absent. Returns True when rows were written."""
    f3.ensure(database)
    db = fv.connect(database)
    count = db.execute('SELECT COUNT(*) FROM ml_feature_candidates WHERE candidate_version=?', (CANDIDATE_VERSION,)).fetchone()[0]
    if count:
        db.close()
        return False
    out = derive(db)
    db.close()
    with sqlite3.connect(database) as w:
        w.executemany('INSERT INTO ml_feature_candidates VALUES(?,?,?,?)',
                      [(CANDIDATE_VERSION, s, json.dumps(values), json.dumps({})) for s, values in out.items()])
    return True


def load(database, label_roles=()):
    """The 22 `latest_v3` inputs plus the `research_v3` candidates for every open site."""
    rows = f3.load(database, label_roles)
    db = fv.connect(database)
    extra = {r[0]: json.loads(r[1]) for r in db.execute('SELECT location_id, features_json FROM ml_feature_candidates WHERE candidate_version=?', (CANDIDATE_VERSION,))}
    db.close()
    for r in rows:
        r.update({k: extra[r['location_id']][k] for k in FEATURES})
    return rows
