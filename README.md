# Colorado orphan well site priority

Colorado ranks its orphaned oil and gas well sites Low, Medium or High
priority for cleanup. This project trains a model to predict that category
from public well and inspection records, and serves it in a review app. A
reviewer can compare the model's suggestion with the official category and see
the records behind each site.

The trained model matches the official category on 75.3% of the 450 sites in
the test set. See [results](docs/RESULTS.md).

A team project for CPE 595 Applied Machine Learning at Stevens Institute of
Technology, by Samuel Malwal, Ashwin Azhagiri and Janvi Balar.

## Parts

| Part | Folder | What it does |
| --- | --- | --- |
| Database build | `data_build/` | Turns the public source files into one SQLite database |
| Training | `training/` | Computes the model features, trains and evaluates the classifier, and saves it to `artifacts/model/` |
| Server | `app/server/` | Scores sites with the trained model and serves the API and the review app |
| Review app | `app/ui/` | Review queue, site lookup and details, map, charts and an admin page. Plain JavaScript with no build step |

The server does not train. It reads the database and the trained model, and
computes model features through `training/inference.py`.

## Set up

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then
run this from the repository root. uv installs Python 3.12 if it is missing.

```bash
uv sync --locked
```

Dependencies are listed in `pyproject.toml` and pinned in `uv.lock`. The model
is built with scikit-learn. `requirements.txt` holds the same pinned versions
for use without uv: `pip install -r requirements.txt` on Python 3.12.

## Build the database

```bash
uv run --locked python -B data_build/build_research_db.py --phase all
uv run --locked python -B training/build_ml_dataset.py --output-dir artifacts/local_baseline
uv run --locked python -B training/inference.py --prepare
```

This creates `data/amlp.sqlite` from the source files in `data/raw/`. Allow
about seven minutes and 4.6 GiB. The database is not stored in Git, and an
existing database file is not overwritten. See
[data layers](docs/DATA_LAYERS.md#query-and-rebuild).

## Run the app

```bash
uv run --locked python app/server/serve_api.py --static app/ui
```

Open <http://127.0.0.1:8080/>. The review app reads live data from the
server. Add `?api=mock` to see its bundled copy of the November 8, 2026 data
instead. The server listens on `$PORT` when it is set. At startup it checks the
database and the model, and answers `503` if a check fails.

To upload newer state files from the admin page, create an operator account
and start the server with it. Keep the credentials file outside Git.

```bash
uv run --locked python app/server/serve_api.py --add-operator ~/operators.json --user admin1
uv run --locked python app/server/serve_api.py --static app/ui --operator-credentials ~/operators.json
```

An upload takes the two Colorado GIS archives, `OWP_SHP.ZIP` and
`WELLS_SHP.ZIP`. The server rebuilds the model features, scores every site
with the same trained model and publishes the result. Nothing is retrained.
Published snapshots and uploads are kept in `data/serving/`.

Other options: `--viewer-credentials` requires reviewers to sign in, and
`--allow-origin` lets a review app served from another address call the API.
See the [API contract](API.md) and [hosting options](docs/DEPLOYMENT.md).

## Score sites from the command line

```bash
uv run --locked python training/inference.py 159818 312749   # chosen sites
uv run --locked python training/inference.py                 # all 2,263 open sites
```

## Run the tests

```bash
uv run --locked python -B -m unittest discover -s tests -q
uv run --locked python app/server/check_api.py http://127.0.0.1:8080
```

The first command runs the Python tests. Tests that need the database are
skipped when it has not been built. The second checks a running server against
the API contract. The review app's browser tests are described in
[its README](app/ui/README.md#run-the-tests).

## Repository layout

| Path | Contents |
| --- | --- |
| `data_build/` | Readers for each source format and the database build command |
| `training/` | Model features, training, evaluation, and `inference.py`, which the server calls |
| `training/research/` | The experiments behind the results. Not needed to run the app |
| `app/server/` | The server: API, sign-in, uploads and publishing |
| `app/ui/` | The review app and its tests |
| `tests/` | Python tests |
| `data/raw/` | Source files as downloaded, by publisher |
| `data/reference/` | County boundaries and reference files the database build reads |
| `artifacts/` | The trained model in `artifacts/model/`, and [earlier models](artifacts/README.md) |
| `docs/` | Documentation, the final report and the presentations |
| `archives/` | Early prototypes and notes, kept for the record |

## Documentation

| Topic | Start here |
| --- | --- |
| Results | [Results](docs/RESULTS.md), [model features](docs/MODEL_INPUTS.md), [experiments](docs/research/MODEL_IMPROVEMENT.md) |
| Data | [Data layers and rebuild](docs/DATA_LAYERS.md) |
| API | [API contract](API.md), [OpenAPI examples](docs/openapi.json) |
| Review app | [Review app README](app/ui/README.md) |
| Hosting | [Hosting options](docs/DEPLOYMENT.md) |
| Final report and slides | [Report source](docs/report/README.md), [presentations](docs/presentations/README.md) |

## AI tools used

- **Claude Code and OpenAI Codex:** the database build, the model features, the training code and the experiments.
- **Claude Code in VS Code:** the server, operator sign-in, uploads and tests.
- **Claude:** the review app, planning and documentation.

Every change was read, run and tested before it was merged.
