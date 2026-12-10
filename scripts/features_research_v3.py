"""Candidate inputs `research_v3`: inspection findings, community context and time on the official list.

These follow the state's published scoring factors. Inspection records carry a result code per item: S satisfactory, U unsatisfactory, V violation.
Stormwater records also carry a control-measure status: P, I inadequate, F failed. These map onto
the state's stormwater and surface-equipment scoring factors. Same snapshot, cutoff and site
attribution rules as the earlier candidates. A site without inspection history gets NULL, and a
site with history and no adverse finding gets zero.

Community context comes from Colorado's disproportionately impacted community layer (CDPHE,
November 2024), one polygon per 2020 Census block group. Time on the list uses only whether a
site appears in the earlier official lists we hold. Earlier categories and scores are never read.
"""
import json
import math
import sqlite3
from collections import defaultdict
from datetime import date

if __package__:
    from . import download_di_communities as communities
    from . import features_research_v2 as rv
    from . import features_v2 as fv
    from . import features_v3 as f3
    from .add_population_features import geometry_position
else:
    import download_di_communities as communities
    import features_research_v2 as rv
    import features_v2 as fv
    import features_v3 as f3
    from add_population_features import geometry_position

CANDIDATE_VERSION = 'research_v3'
ADVERSE = ('U', 'V')
KINDS = {'locations': 'location', 'stormwaters': 'stormwater', 'tankberms': 'tank_berm', 'pits': 'pit', 'wellidles': 'idle_well'}
BLOCKS = {
    'F13_findings_by_kind': [f'adverse_{name}_documents' for name in KINDS.values()],
    'F14_findings_summary': ['adverse_documents', 'adverse_document_share', 'violation_documents',
                             'days_since_last_adverse_finding', 'stormwater_control_inadequate_documents'],
    'F15_community_context': ['di_flag_count', 'enviroscreen_percentile', 'block_group_population_density',
                              'floodplain_percent', 'impaired_streams_index'],
    'F16_years_on_list': ['years_on_official_list'],
}
FINDING_FEATURES = BLOCKS['F13_findings_by_kind'] + BLOCKS['F14_findings_summary']
# Earlier official lists held in the database, with the year each was published.
EARLIER_LISTS = {'gis_2019_07_01': 2019, 'annual_2021_07_01': 2021, 'annual_2025_07_01': 2025, 'gis_2025_11_10': 2025}
SNAPSHOT_YEAR = 2026
FEATURES = [k for block in BLOCKS.values() for k in block]
DEFINITIONS = {
    **{f'adverse_{name}_documents': f'Distinct inspections up to the cutoff with an unsatisfactory or violation {name.replace("_", " ")} item.'
       for name in KINDS.values()},
    'adverse_documents': 'Distinct inspections up to the cutoff with any unsatisfactory or violation item of the five kinds.',
    'adverse_document_share': 'adverse_documents divided by all inspections of the site up to the cutoff.',
    'violation_documents': 'Distinct inspections up to the cutoff with any violation item of the five kinds.',
    'days_since_last_adverse_finding': 'Days from the latest unsatisfactory or violation item to the cutoff. NULL when there is none.',
    'stormwater_control_inadequate_documents': 'Distinct inspections up to the cutoff with a stormwater control measure marked inadequate or failed.',
    'di_flag_count': 'Number of disproportionately impacted community flags for the block group containing the site (CDPHE, November 2024).',
    'enviroscreen_percentile': 'Colorado EnviroScreen percentile score of that block group.',
    'block_group_population_density': 'Block group population divided by its area in square kilometers.',
    'floodplain_percent': 'Share of that block group in a floodplain, from Colorado EnviroScreen.',
    'impaired_streams_index': 'Impaired streams and rivers indicator of that block group, from Colorado EnviroScreen.',
    'years_on_official_list': '2026 minus the year of the earliest held official list containing the site (2019, 2021 or 2025). Zero when it first appears in 2026. Lists for 2020 and 2022 to 2024 are not held, so this is coarse.',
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


def polygon_area_km2(geometry):
    """Approximate area of a longitude/latitude polygon, outer rings minus holes."""
    polygons = [geometry['coordinates']] if geometry['type'] == 'Polygon' else geometry['coordinates']
    total = 0.0
    for polygon in polygons:
        for i, ring in enumerate(polygon):
            twice = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))
            latitude = sum(point[1] for point in ring) / len(ring)
            area = abs(twice) / 2 * 111.32 ** 2 * math.cos(math.radians(latitude))
            total += area if i == 0 else -area
    return total


def prepare_groups(groups):
    """Block groups with a bounding box and area, ready for point lookups."""
    prepared = []
    for g in groups:
        polygons = [g['geometry']['coordinates']] if g['geometry']['type'] == 'Polygon' else g['geometry']['coordinates']
        points = [point for polygon in polygons for point in polygon[0]]
        box = (min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points))
        prepared.append((box, polygon_area_km2(g['geometry']), g))
    return prepared


def community_values(point, prepared):
    """Context values for a (latitude, longitude) point, or all NULL when no block group contains it."""
    values = dict.fromkeys(BLOCKS['F15_community_context'])
    if point is None:
        return values
    x, y = point[1], point[0]
    for (xmin, ymin, xmax, ymax), area, g in prepared:
        if xmin <= x <= xmax and ymin <= y <= ymax and geometry_position((x, y), g['geometry']):
            values.update(di_flag_count=g['di_flag_count'], enviroscreen_percentile=g['enviroscreen_percentile'],
                          floodplain_percent=g['floodplain_percent'], impaired_streams_index=g['impaired_streams_index'],
                          block_group_population_density=g['population'] / area if g['population'] is not None and area > 0 else None)
            return values
    return values


def years_on_list(listed_years):
    """Years since the earliest held list containing the site. Zero when it is new in the current snapshot."""
    return SNAPSHOT_YEAR - min(listed_years) if listed_years else 0


def derive(db, groups):
    """All `research_v3` candidates for every open site, keyed by Location ID."""
    out = derive_findings(db)
    points = {r[0]: json.loads(r[1]).get('point') for r in db.execute(
        'SELECT location_id, provenance_json FROM ml_feature_candidates WHERE candidate_version=?', (rv.CANDIDATE_VERSION,))}
    prepared = prepare_groups(groups)
    listed = defaultdict(list)
    lists = ','.join(f"'{k}'" for k in EARLIER_LISTS)
    for r in db.execute(f'SELECT location_id, snapshot_id FROM harm_site_labels WHERE snapshot_id IN ({lists})'):
        listed[r[0]].append(EARLIER_LISTS[r[1]])
    for s in out:
        out[s].update(community_values(points.get(s), prepared))
        out[s]['years_on_official_list'] = years_on_list(listed[s])
    return out


def derive_findings(db):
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
    return {s: summarise(inspections[s], findings[s], cutoff) if s in inspections else dict.fromkeys(FINDING_FEATURES) for s in sites}


def ensure(database, raw_dir=communities.RAW_DIR):
    """Create the `research_v3` candidates when absent. Returns True when rows were written."""
    f3.ensure(database)
    db = fv.connect(database)
    count = db.execute('SELECT COUNT(*) FROM ml_feature_candidates WHERE candidate_version=?', (CANDIDATE_VERSION,)).fetchone()[0]
    if count:
        db.close()
        return False
    out = derive(db, communities.load(raw_dir))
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
