"""Site context inputs: location, ownership and the other round 1 candidates.

The current model uses three of these: distance to the nearest place, distance to the nearest
city, and surface ownership. The rest were compared in round 1 and not adopted. All are stored
together in `ml_feature_candidates` under the version name `research_v2`. They use the
November 8, 2026 snapshot and cutoff. Town features use 2020 Census places.
"""
import json
import math
import sqlite3
from collections import defaultdict
from datetime import date

import numpy as np

if __package__:
    from . import download_census_places as places_source
    from . import features_v2 as fv
else:
    import download_census_places as places_source
    import features_v2 as fv

CANDIDATE_VERSION = 'research_v2'
EARTH_RADIUS_KM = 6371.0088
CITY_POPULATION = 10_000
EQUIPMENT_KINDS = {'tankberms': 'has_tank_berm_inspection', 'pits': 'has_pit_inspection',
                   'wellidles': 'has_idle_well_inspection', 'bradenheads': 'has_bradenhead_inspection'}

# Blocks follow the feature IDs in the working plan (F1, F2, ...).
BLOCKS = {
    'F1_town_population': {'numeric': ['town_population_potential_h5km', 'town_population_potential_h20km'], 'categorical': []},
    'F2_town_distance': {'numeric': ['distance_to_nearest_place_km', 'distance_to_nearest_city_km'], 'categorical': []},
    'F3_county_population': {'numeric': ['county_population_2025'], 'categorical': []},
    'F4_surface_ownership': {'numeric': [], 'categorical': ['surface_ownership']},
    'F7_equipment': {'numeric': list(EQUIPMENT_KINDS.values()), 'categorical': []},
    'F10_action_recency': {'numeric': ['days_since_last_corrective_action'], 'categorical': []},
    # Diagnostic only. The field is blank for every unranked site, so it is kept out of combined sets.
    'tank_battery_diagnostic': {'numeric': [], 'categorical': ['tank_battery']},
}
DIAGNOSTIC_BLOCKS = ['tank_battery_diagnostic']
NUMERIC = [k for block in BLOCKS.values() for k in block['numeric']]
CATEGORICAL = [k for block in BLOCKS.values() for k in block['categorical']]
FEATURES = NUMERIC + CATEGORICAL

DEFINITIONS = {
    'town_population_potential_h5km': 'Sum over 2020 Census places of population * 2**(-distance_km/5). Weighted persons.',
    'town_population_potential_h20km': 'Sum over 2020 Census places of population * 2**(-distance_km/20). Weighted persons.',
    'distance_to_nearest_place_km': 'Great-circle km to the nearest 2020 Census place with any residents.',
    'distance_to_nearest_city_km': f'Great-circle km to the nearest 2020 Census place with at least {CITY_POPULATION:,} residents.',
    'county_population_2025': 'Census Vintage 2025 estimate for the county containing the site (population_v1).',
    'surface_ownership': 'Surface owner in the program site file. NULL when a site has conflicting values.',
    'tank_battery': 'Tank battery entry in the program site file: on_site, non_contiguous, off_site or none. NULL when blank; mixed when rows disagree.',
    'has_tank_berm_inspection': '1 when any inspection up to the cutoff has a tank or berm record, else 0. NULL without inspection history.',
    'has_pit_inspection': '1 when any inspection up to the cutoff has a pit record, else 0. NULL without inspection history.',
    'has_idle_well_inspection': '1 when any inspection up to the cutoff has an idle-well record, else 0. NULL without inspection history.',
    'has_bradenhead_inspection': '1 when any inspection up to the cutoff has a bradenhead record, else 0. NULL without inspection history.',
    'days_since_last_corrective_action': 'Days from the latest nonblank corrective action to the cutoff. NULL when none is recorded.',
}


def site_point(points):
    """One point per site: highest latitude, ties broken by highest longitude."""
    return max(points, key=lambda p: (p[0], p[1])) if points else None


def distances_km(sites, places):
    """Great-circle distances, one row per site and one column per place. Inputs are (latitude, longitude) in degrees."""
    a = np.radians(np.asarray(sites, dtype=float))[:, None, :]
    b = np.radians(np.asarray(places, dtype=float))[None, :, :]
    h = np.sin((b[..., 0] - a[..., 0]) / 2) ** 2 + np.cos(a[..., 0]) * np.cos(b[..., 0]) * np.sin((b[..., 1] - a[..., 1]) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(h, 0, 1)))


def town_features(points, places):
    """Population potential at two half-weight distances and two nearest-place distances for each site point."""
    populated = [p for p in places if p['population'] > 0]
    d = distances_km(points, [(p['latitude'], p['longitude']) for p in populated])
    population = np.array([p['population'] for p in populated], dtype=float)
    city = population >= CITY_POPULATION
    return {'town_population_potential_h5km': (population * 2.0 ** (-d / 5)).sum(axis=1),
            'town_population_potential_h20km': (population * 2.0 ** (-d / 20)).sum(axis=1),
            'distance_to_nearest_place_km': d.min(axis=1),
            'distance_to_nearest_city_km': d[:, city].min(axis=1)}


def tank_battery(values):
    kinds = set()
    for value in values:
        text = (value or '').strip()
        if not text:
            continue
        lowered = text.lower()
        kinds.add('none' if lowered == 'none' else 'on_site' if '(on-site)' in lowered else 'non_contiguous' if 'non-contiguous' in lowered
                  else 'off_site' if '(off-site)' in lowered else 'other')
    return next(iter(kinds)) if len(kinds) == 1 else 'mixed' if kinds else None


def derive(db, places):
    """Candidate values and provenance for every open site, keyed by Location ID."""
    cohort = f"SELECT location_id FROM ml_features WHERE dataset_version='{fv.BASE_DATASET}'"
    sites = [r[0] for r in db.execute(cohort + ' ORDER BY location_id')]
    out = {s: dict.fromkeys(FEATURES) for s in sites}
    provenance = {s: {} for s in sites}

    # Program site file: coordinates, ownership and tank battery.
    points, surface, tanks, rows_used = defaultdict(set), defaultdict(set), defaultdict(list), defaultdict(list)
    for r in db.execute(f"""SELECT _raw_row_number, TRIM(SiteID) site, Latitude, Longitude, TRIM(Surface) surface, TankBatter
                            FROM raw_ecmc_owp WHERE _raw_source_id='owp_2026' AND TRIM(TypeID)='Location ID' AND TRIM(SiteID) IN ({cohort})"""):
        rows_used[r['site']].append(r['_raw_row_number'])
        try:
            lat, lon = float(r['Latitude']), float(r['Longitude'])
            if math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
                points[r['site']].add((lat, lon))
        except (TypeError, ValueError):
            pass
        if r['surface']:
            surface[r['site']].add(r['surface'])
        tanks[r['site']].append(r['TankBatter'])
    located = [s for s in sites if points[s]]
    chosen = {s: site_point(points[s]) for s in located}
    if located:
        town = town_features([chosen[s] for s in located], places)
        for i, s in enumerate(located):
            for k, values in town.items():
                out[s][k] = float(values[i])
    for s in sites:
        out[s]['surface_ownership'] = next(iter(surface[s])) if len(surface[s]) == 1 else None
        out[s]['tank_battery'] = tank_battery(tanks[s])
        provenance[s] = {'site_file_rows': sorted(rows_used[s]), 'point': chosen.get(s), 'points_available': len(points[s])}

    # County population is an optional research input. A freshly built database does not have its table.
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='ml_population_features'").fetchone():
        for r in db.execute("SELECT location_id, county_population_2025 FROM ml_population_features WHERE feature_version='population_v1'"):
            if r['location_id'] in out:
                out[r['location_id']]['county_population_2025'] = r['county_population_2025']

    base = {r['location_id']: r for r in db.execute(f"SELECT location_id, inspection_recency_days FROM ml_features WHERE dataset_version='{fv.BASE_DATASET}'")}
    for s in sites:
        b = base[s]
        if b['inspection_recency_days'] is not None:
            for column in EQUIPMENT_KINDS.values():
                out[s][column] = 0

    # Inspection children, with the same site attribution and cutoff rules as the `research_v1` inputs.
    children = f"""FROM harm_inspection_children ch JOIN harm_inspections i USING(inspection_id)
        WHERE i.location_id IN ({cohort}) AND (ch.location_id IS NULL OR ch.location_id=i.location_id)
          AND i.inspection_date IS NOT NULL AND substr(i.inspection_date,1,10)<='{fv.CUTOFF}'
          AND (ch.event_date IS NULL OR substr(ch.event_date,1,10)<='{fv.CUTOFF}')"""
    kinds = ','.join(f"'{k}'" for k in EQUIPMENT_KINDS)
    for r in db.execute(f"SELECT DISTINCT i.location_id site, ch.record_kind kind {children} AND ch.record_kind IN ({kinds})"):
        if base[r['site']]['inspection_recency_days'] is not None:
            out[r['site']][EQUIPMENT_KINDS[r['kind']]] = 1
    cutoff = date.fromisoformat(fv.CUTOFF)
    latest = f"MAX(substr(CASE WHEN ch.event_date IS NULL OR ch.event_date='' THEN i.inspection_date ELSE ch.event_date END,1,10))"
    for r in db.execute(f"""SELECT i.location_id site, {latest} latest {children} AND ch.record_kind='correctiveactions'
                            AND ch.corrective_action_raw IS NOT NULL AND ch.corrective_action_raw<>'' GROUP BY i.location_id"""):
        if base[r['site']]['inspection_recency_days'] is not None:
            out[r['site']]['days_since_last_corrective_action'] = (cutoff - date.fromisoformat(r['latest'])).days
    return out, provenance


def ensure(database, raw_dir=places_source.RAW_DIR):
    """Create the `research_v2` candidates when absent. Returns True when rows were written."""
    fv.ensure_candidates(database)
    db = fv.connect(database)
    count = db.execute('SELECT COUNT(*) FROM ml_feature_candidates WHERE candidate_version=?', (CANDIDATE_VERSION,)).fetchone()[0]
    if count:
        db.close()
        return False
    out, provenance = derive(db, places_source.load(raw_dir))
    db.close()
    with sqlite3.connect(database) as w:
        w.executemany('INSERT INTO ml_feature_candidates VALUES(?,?,?,?)',
                      [(CANDIDATE_VERSION, s, json.dumps(out[s]), json.dumps(provenance[s])) for s in out])
    return True


def load(database, label_roles=()):
    """The 19 `latest_v2` inputs plus the `research_v2` candidates for every open site."""
    rows = fv.load(database, label_roles)
    db = fv.connect(database)
    extra = {r[0]: json.loads(r[1]) for r in db.execute('SELECT location_id, features_json FROM ml_feature_candidates WHERE candidate_version=?', (CANDIDATE_VERSION,))}
    db.close()
    for r in rows:
        if r['location_id'] not in extra:
            raise ValueError(f'Site {r["location_id"]} has no {CANDIDATE_VERSION} candidates')
        r.update({k: extra[r['location_id']][k] for k in FEATURES})
    return rows


def columns(blocks):
    """Ordered numeric and categorical inputs: the 19 `latest_v2` inputs plus the named blocks."""
    numeric = fv.NUMERIC + [k for b in blocks for k in BLOCKS[b]['numeric']]
    categorical = fv.CATEGORICAL + [k for b in blocks for k in BLOCKS[b]['categorical']]
    return numeric, categorical


def matrix(rows, numeric, categorical):
    return np.array([[np.nan if r[k] is None else r[k] for k in numeric] + [r[k] or 'Unknown' for k in categorical] for r in rows], dtype=object)
