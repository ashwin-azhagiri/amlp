"""Run the selected classifier on sites in the application database.

This is the one module a server needs for predictions:

    from inference import load_model, predict
    model = load_model()                                  # once, at startup
    rows = predict('data/amlp.sqlite', model=model)       # every open site
    rows = predict('data/amlp.sqlite', ['159818'], model) # chosen sites

Run `python scripts/inference.py --prepare` once after building the database. It adds
the derived inputs the models need. Prediction itself only reads the database.

The model folder decides which inputs are used, so any saved release works:

    model = load_model('artifacts/latest_v3')             # an earlier release
"""
import argparse
import hashlib
import json
import pickle
import sqlite3
from pathlib import Path

if __package__:
    from . import features_research_v2 as rv
    from . import features_research_v3 as source
else:
    import features_research_v2 as rv
    import features_research_v3 as source

MODEL_DIR = Path(__file__).resolve().parent.parent / 'artifacts' / 'latest_v4'


def prepare(database):
    """Add the derived inputs to a freshly built database. Safe to run again."""
    return source.ensure(database)


def load_model(model_dir=MODEL_DIR):
    """The saved classifier with its input list. Only load model files from this repository."""
    model_dir = Path(model_dir)
    data = (model_dir / 'model.pkl').read_bytes()
    if hashlib.sha256(data).hexdigest() != json.loads((model_dir / 'training.json').read_text())['artifact_sha256']:
        raise ValueError('model.pkl does not match training.json')
    model = pickle.loads(data)
    if model['features'] != model['numeric'] + model['categorical']:
        raise ValueError('The model file lists its inputs inconsistently')
    return model


def features(database, location_ids=None):
    """Every available model input for the chosen sites, or for every open site."""
    try:
        rows = source.load(database)
    except (sqlite3.OperationalError, ValueError) as error:
        raise ValueError(f'Model inputs are missing. Run: python scripts/inference.py --prepare ({error})') from None
    if location_ids is None:
        return rows
    by_id = {r['location_id']: r for r in rows}
    unknown = [s for s in location_ids if str(s) not in by_id]
    if unknown:
        raise KeyError(f'Unknown Location ID: {", ".join(map(str, unknown))}')
    return [by_id[str(s)] for s in location_ids]


def predict(database, location_ids=None, model=None):
    """One result per site: predicted category, class probabilities and which inputs were missing."""
    model = model or load_model()
    rows = features(database, location_ids)
    classifier = model['classifier']
    absent = [k for k in model['features'] if rows and k not in rows[0]]
    if absent:
        raise ValueError(f'The feature code does not provide: {", ".join(absent)}')
    X = rv.matrix(rows, model['numeric'], model['categorical'])
    categories = classifier.predict(X)
    probabilities = classifier.predict_proba(X)
    return [{'location_id': r['location_id'], 'model_version': model['contract_version'],
             'predicted_category': str(category),
             'class_probabilities_uncalibrated': {str(c): float(p) for c, p in zip(classifier.classes_, row)},
             'missing_features': [k for k in model['features'] if r[k] is None]}
            for r, category, row in zip(rows, categories, probabilities)]


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('location_id', nargs='*', help='Location IDs to score. Omit to score every open site.')
    p.add_argument('--database', default='data/amlp.sqlite')
    p.add_argument('--prepare', action='store_true', help='add the derived model inputs to the database, then exit')
    a = p.parse_args()
    try:
        if a.prepare:
            print('Derived inputs added.' if prepare(a.database) else 'Derived inputs already present.')
        else:
            print(json.dumps(predict(a.database, a.location_id or None), indent=2))
    except (ValueError, KeyError, FileNotFoundError, sqlite3.Error) as error:
        p.exit(2, f'Prediction error: {error}\n')
