"""Download 2020 Census places (incorporated places and CDPs) with population and an internal point.

Source: the Census Bureau's TIGERweb service for the 2020 Census. Incorporated places and
Census designated places do not overlap, so summing them never counts a resident twice.
Colorado and the seven adjoining states are kept so towns across the border are included.
"""
import argparse
import hashlib
import json
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SERVICE = 'https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/tigerWMS_Census2020/MapServer'
LAYERS = {'incorporated': 26, 'cdp': 28}
STATES = {'04': 'AZ', '08': 'CO', '20': 'KS', '31': 'NE', '35': 'NM', '40': 'OK', '49': 'UT', '56': 'WY'}
FIELDS = 'GEOID,STATE,NAME,LSADC,FUNCSTAT,POP100,INTPTLAT,INTPTLON'
RAW_DIR = Path('data/raw/us_census/2020_places')


def parse(content, state, kind):
    document = json.loads(content)
    if 'features' not in document or document.get('exceededTransferLimit'):
        raise ValueError('Unexpected or truncated TIGERweb response')
    places = []
    for feature in document['features']:
        a = feature['attributes']
        lat, lon, population = float(a['INTPTLAT']), float(a['INTPTLON']), int(a['POP100'])
        if a['STATE'] != state or not a['GEOID'].startswith(state) or population < 0 or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f'Invalid place record {a}')
        places.append({'geoid': a['GEOID'], 'name': a['NAME'], 'kind': kind, 'state': STATES[state],
                       'population': population, 'latitude': lat, 'longitude': lon})
    if not places:
        raise ValueError('No places returned')
    return places


def download(raw_dir=RAW_DIR):
    raw_dir = Path(raw_dir)
    manifest_path = raw_dir / 'download_manifest.json'
    if manifest_path.exists():
        raise ValueError('Places already downloaded; preserve them and use a new directory')
    raw_dir.mkdir(parents=True, exist_ok=True)
    files = {}
    for state in STATES:
        for kind, layer in LAYERS.items():
            query = urllib.parse.urlencode({'where': f"STATE='{state}'", 'outFields': FIELDS, 'returnGeometry': 'false',
                                            'orderByFields': 'GEOID', 'f': 'json'})
            url = f'{SERVICE}/{layer}/query?{query}'
            request = urllib.request.Request(url, headers={'User-Agent': 'python-urllib'})
            name = f'{STATES[state].lower()}_{kind}.json'
            for attempt in range(5):
                if (raw_dir / name).exists():
                    # Resume an interrupted run: keep a response that already parses.
                    content = (raw_dir / name).read_bytes()
                    places = parse(content, state, kind)
                    break
                # The service occasionally answers with an error document; ask again.
                try:
                    with urllib.request.urlopen(request, timeout=120) as response:
                        content = response.read()
                    places = parse(content, state, kind)
                    break
                except (ValueError, KeyError, OSError):
                    if attempt == 4:
                        raise
                    time.sleep(3 * (attempt + 1))
            (raw_dir / name).write_bytes(content)
            files[name] = {'url': url, 'sha256': hashlib.sha256(content).hexdigest(), 'bytes': len(content), 'places': len(places),
                           'population': sum(p['population'] for p in places)}
    manifest_path.write_text(json.dumps({
        'source': 'U.S. Census Bureau TIGERweb, 2020 Census layers', 'population_field': 'POP100, 2020 Census count',
        'point_field': 'INTPTLAT/INTPTLON, internal point', 'census_date': '2020-04-01',
        'retrieved_at': datetime.now(timezone.utc).isoformat(), 'files': files}, indent=2) + '\n')
    return files


def load(raw_dir=RAW_DIR):
    """All places from the preserved responses, after checking their hashes."""
    raw_dir = Path(raw_dir)
    manifest = json.loads((raw_dir / 'download_manifest.json').read_text())
    by_code = {v: k for k, v in STATES.items()}
    places = []
    for name, item in sorted(manifest['files'].items()):
        content = (raw_dir / name).read_bytes()
        if hashlib.sha256(content).hexdigest() != item['sha256']:
            raise ValueError(f'{name} differs from the preserved manifest')
        state, kind = name.removesuffix('.json').split('_', 1)
        places.extend(parse(content, by_code[state.upper()], kind))
    if len({p['geoid'] for p in places}) != len(places):
        raise ValueError('Duplicate place')
    return places


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--raw-dir', default=str(RAW_DIR))
    a = p.parse_args()
    for name, item in download(a.raw_dir).items():
        print(f"{name}: {item['places']} places, population {item['population']:,}")
