"""The 23-input feature contract `latest_v4`.

The 22 `latest_v3` inputs plus years on the official list. The saved `latest_v4` model is
trained on exactly this list.
"""
if __package__:
    from . import features_research_v2 as rv
    from . import features_research_v3 as r3
    from . import features_v3 as f3
else:
    import features_research_v2 as rv
    import features_research_v3 as r3
    import features_v3 as f3

CONTRACT_VERSION = 'latest_v4'
BLOCKS = ['F16_years_on_list']
NUMERIC = f3.NUMERIC + [k for b in BLOCKS for k in r3.BLOCKS[b]]
CATEGORICAL = f3.CATEGORICAL
FEATURES = NUMERIC + CATEGORICAL
ADDED = [k for k in FEATURES if k not in f3.FEATURES]


def ensure(database):
    """Add the derived inputs to a freshly built database. Safe to run again."""
    return r3.ensure(database)


def load(database, label_roles=()):
    """One dict per open site, ordered by Location ID, with the 23 inputs."""
    return r3.load(database, label_roles)


def matrix(rows):
    """Design matrix in contract order."""
    return rv.matrix(rows, NUMERIC, CATEGORICAL)
