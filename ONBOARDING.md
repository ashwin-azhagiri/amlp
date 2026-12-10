# AMLP team onboarding

See the [roadmap](ROADMAP.md) for milestones and the [API contract](API.md)
and [OpenAPI examples](docs/openapi.json) for integration details.

## Product and ownership

We are building a read-only review queue for open Colorado orphan sites. The app
shows the official priority when available, the model's suggested priority, and
the source data behind each site. The queue and charts use the same November
snapshot through the API for the first integration.

| Owner | Responsibility | First deliverable |
| --- | --- | --- |
| **Janvi — frontend** | Build the queue, site details, maps, and charts. Use one API client with the same response shapes for mocks and the live server. | Render ranked and unranked sites from the OpenAPI examples and build charts from the site export. |
| **Sam — backend** | Build the Python HTTP server and read API using the full SQLite database for site records, map coordinates, wells, inspections, and model features. | Serve site search, predictions, maps/charts export, and readiness from the November database and saved forest. |
| **Ashwin — model** | Own feature engineering, training, evaluation, and the versioned model bundle and scoring interface. | Compare the 19-feature classifier with the saved forest on the frozen November data. Provide the selected model, feature schema, and reference predictions for backend integration. |

Branch from the shared `main`. Janvi can start with mocks while Sam connects
the saved forest and full database to the API. Coordinate any new response
fields or model inputs with the teammate who consumes them.

## Python setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) for your
platform. Run these commands from the repository root.

```bash
uv python install 3.12
uv sync --locked
uv run --locked python --version
uv run --locked python -B -m unittest discover -s tests -q
```

## Build the application database

Sam and Janvi should each build the full November database for local development.
Run from the repository root on a fresh checkout.

```bash
uv run --locked python -B scripts/build_research_db.py --phase all
uv run --locked python -B scripts/build_ml_dataset.py --output-dir artifacts/local_baseline
uv run --locked python -B scripts/inference.py --prepare
uv run --locked python scripts/inference.py 159818
```

These commands create `data/amlp.sqlite` with raw, harmonized, and frozen
`latest_v1` ML tables. They use the tracked November inputs and saved model.
Allow roughly 4.6 GiB plus working space. The recorded baseline rebuild took
about seven minutes on this machine. Existing database files and dataset
versions are protected against overwrite. If already built, check the tables
before running either build again. See [database rebuild details](docs/DATA_LAYERS.md#query-and-rebuild).

Sam serves the UI through the API. Janvi uses her local database when running
the backend for development and integration. The deployed app uses one full
database on the backend host.

The `--prepare` step adds the derived inputs that the saved models need.
Run it once after building the database. It is safe to run again.

The test prediction should return `Medium` for `159818`. Site `312749` is known
to the model and has no official category. The two examples are useful for
checking integration. The shared Python environment is pinned by `.python-version`,
`pyproject.toml`, and `uv.lock`.

## Run inference

The current model is the 23-input classifier `latest_v4`. Its file is
`artifacts/latest_v4/model.pkl`, tracked in Git. Nobody needs to retrain it.
It adds distance to the nearest town, surface ownership and years on the
official list to the 19 inputs of `latest_v2`. In development cross-validation
it scores 74.23% against 72.04%. It has not been scored on the held-out sites.
The 19-input model's [held-out results](docs/CLASSIFIER_V2_RESULTS.md) are the
latest tested figures. The [improvement research](docs/research/MODEL_IMPROVEMENT.md)
records each round.

`scripts/inference.py` is the one module the server needs. It reads the model
inputs from the database and returns predictions.

```python
from inference import load_model, predict

model = load_model()                                    # once, at startup
rows = predict("data/amlp.sqlite", model=model)         # every open site
rows = predict("data/amlp.sqlite", ["159818"], model)   # chosen sites
```

The model folder decides which inputs are used. `load_model("artifacts/latest_v3")`
or `load_model("artifacts/latest_v2")` runs an earlier model through the same
`predict`, and a later release works the same way with no code change.

Each result has `location_id`, `model_version`, `predicted_category`,
`class_probabilities_uncalibrated`, and `missing_features`. An unknown Location
ID raises `KeyError`. A database without the derived inputs raises `ValueError`
naming the `--prepare` command. Prediction only reads the database.

From the command line:

```bash
uv run --locked python scripts/inference.py 159818 312749   # chosen sites
uv run --locked python scripts/inference.py                 # all 2,263 open sites
```

`scripts/predict.py` still runs the Midterm eight-input forest and stays
available as the baseline.

## Development rules

- Use `uv run --locked` for Python commands. For intentional dependency changes,
  agree on the need, use `uv add` or `uv remove`, and commit `pyproject.toml` and
  `uv.lock` together. Avoid installing into system Python or using the archived
  teammate apps' setup instructions to modify the shared environment.
- Build on separate work branches based on the same shared commit. Review changes
  through pull requests and coordinate API or feature-schema changes with the
  affected teammate. Merge after the relevant tests and integration checks pass.
- Keep one row per ECMC Location ID and one source cutoff for each source.
  Preserve unknowns as NULL. Keep labels and scores out of the model inputs.
  Use versioned artifacts for new model and data releases and keep the frozen
  evaluation reproducible.
- Keep live credentials, private working notes, local environments, caches,
  the generated research warehouse, and unpublished upload files outside Git.
  The serving host needs the full application database, approved model, and
  application code.
- Check behavior before handing off. For UI, cover missing official labels,
  missing map pins, and loading and error states. For serving, compare with the CLI and
  check readiness on invalid releases. Keep training and evaluation results in
  the project docs.
