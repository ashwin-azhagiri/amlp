"""Download Colorado's disproportionately impacted community layer (CDPHE, November 2024).

One polygon per 2020 Census block group, with the count of community flags, the Colorado
EnviroScreen percentile, total population and a few environmental indicators. Polygons are
simplified to about 50 m, which is enough to assign a site to its block group.
"""
import argparse
import hashlib
import json
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SERVICE = 'https://services3.arcgis.com/66aUo8zsujfVXRIT/ArcGIS/rest/services/OEJ_Reg3_Nov2024_DI_CBGs_FeatureLayer_view/FeatureServer/0'
FIELDS = {'GEOID': 'geoid', 'D_I_C': 'di_flag_count', 'ES_S_': 'enviroscreen_percentile', 'Ttl_P': 'population',
          'Fldpl': 'floodplain_percent', 'Im___': 'impaired_streams_index'}
RAW_DIR = Path('data/raw/colorado_cdphe/di_communities_2024_11')
PAGE = 1000
EXPECTED = 4048


def parse(content):
    document = json.loads(content)
    if document.get('type') != 'FeatureCollection':
        raise ValueError('Unexpected response')
    groups = []
    for feature in document['features']:
        p, geometry = feature['properties'], feature['geometry']
        if geometry is None or geometry['type'] not in ('Polygon', 'MultiPolygon') or len(p['GEOID']) != 12 or not p['GEOID'].startswith('08'):
            raise ValueError(f'Invalid block group {p.get("GEOID")}')
        groups.append({**{name: p[field] for field, name in FIELDS.items()}, 'geometry': geometry})
    return groups


def download(raw_dir=RAW_DIR):
    raw_dir = Path(raw_dir)
    manifest_path = raw_dir / 'download_manifest.json'
    if manifest_path.exists():
        raise ValueError('Layer already downloaded; preserve it and use a new directory')
    raw_dir.mkdir(parents=True, exist_ok=True)
    files, offset = {}, 0
    while offset < EXPECTED:
        query = urllib.parse.urlencode({'where': '1=1', 'outFields': ','.join(FIELDS), 'orderByFields': 'OBJECTID', 'outSR': 4326,
                                        'maxAllowableOffset': 0.0005, 'geometryPrecision': 5, 'resultOffset': offset,
                                        'resultRecordCount': PAGE, 'f': 'geojson'})
        url = f'{SERVICE}/query?{query}'
        name = f'block_groups_{offset:05d}.geojson'
        for attempt in range(5):
            try:
                if (raw_dir / name).exists():
                    content = (raw_dir / name).read_bytes()
                else:
                    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'python-urllib'}), timeout=180) as response:
                        content = response.read()
                groups = parse(content)
                break
            except (ValueError, KeyError, OSError):
                if attempt == 4:
                    raise
                time.sleep(3 * (attempt + 1))
        (raw_dir / name).write_bytes(content)
        files[name] = {'url': url, 'sha256': hashlib.sha256(content).hexdigest(), 'bytes': len(content), 'block_groups': len(groups)}
        offset += PAGE
    total = sum(f['block_groups'] for f in files.values())
    if total != EXPECTED:
        raise ValueError(f'Expected {EXPECTED} block groups, got {total}')
    manifest_path.write_text(json.dumps({
        'source': 'Colorado Department of Public Health and Environment, disproportionately impacted communities, November 2024',
        'geography': '2020 Census block groups', 'simplification': 'maxAllowableOffset 0.0005 degrees',
        'retrieved_at': datetime.now(timezone.utc).isoformat(), 'files': files}, indent=2) + '\n')
    return files


def load(raw_dir=RAW_DIR):
    """All block groups from the preserved responses, after checking their hashes."""
    raw_dir = Path(raw_dir)
    manifest = json.loads((raw_dir / 'download_manifest.json').read_text())
    groups = []
    for name, item in sorted(manifest['files'].items()):
        content = (raw_dir / name).read_bytes()
        if hashlib.sha256(content).hexdigest() != item['sha256']:
            raise ValueError(f'{name} differs from the preserved manifest')
        groups.extend(parse(content))
    if len({g['geoid'] for g in groups}) != len(groups):
        raise ValueError('Duplicate block group')
    return groups


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--raw-dir', default=str(RAW_DIR))
    a = p.parse_args()
    for name, item in download(a.raw_dir).items():
        print(f"{name}: {item['block_groups']} block groups, {item['bytes']:,} bytes")
