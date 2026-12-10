"""The 22-input feature contract `latest_v3`.

The 19 `latest_v2` inputs plus distance to the nearest place, distance to the nearest city
and surface ownership. The saved `latest_v3` model is trained on exactly this list.
"""
if __package__:
    from . import features_research_v2 as rv
else:
    import features_research_v2 as rv

CONTRACT_VERSION = 'latest_v3'
BLOCKS = ['F2_town_distance', 'F4_surface_ownership']
NUMERIC, CATEGORICAL = rv.columns(BLOCKS)
FEATURES = NUMERIC + CATEGORICAL
ADDED = [k for k in FEATURES if k in rv.FEATURES]


def ensure(database):
    """Add the derived inputs to a freshly built database. Safe to run again."""
    return rv.ensure(database)


def load(database, label_roles=()):
    """One dict per open site, ordered by Location ID, with the 22 inputs."""
    return rv.load(database, label_roles)


def matrix(rows):
    """Design matrix in contract order."""
    return rv.matrix(rows, NUMERIC, CATEGORICAL)
