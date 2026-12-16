# Colorado orphan-site priority classification

Colorado ranks its orphaned oil and gas sites Low, Medium or High priority for
cleanup. This project trains a model to predict that category from public well
and inspection records, and serves it in a review tool. The tool lets a
reviewer compare the model's suggestion with the official category and see the
records behind each site. It is aimed first at open sites that have no official
category yet.

It is a team project for an Applied Machine Learning course at Stevens
Institute of Technology, by Samuel Malwal, Ashwin Azhagiri and Janvi Balar.

## Results

| Model | Inputs | Accuracy |
| --- | ---: | --- |
| Baseline random forest | 8 | 64.89% on 450 held-out sites |
| Boosted-tree classifier | 19 | 72.67% on the same held-out sites |
| **Current model** | 22 | **75.33%** on the same held-out sites |

Always answering Medium would score 43.78%. The goal was 75%. The current
model meets it narrowly: its cross-validation figure is 73.26%, and the
held-out sites were also used for the earlier models. See [results](docs/RESULTS.md) for what each figure means, the
High-priority error counts and the limits.

## How it works

The repository holds two applications and the data build they share.

| Part | Folder | What it does | When it runs |
| --- | --- | --- | --- |
| **Data build** | `data_build/` | Turns the public source files into one SQLite database | Once per data snapshot |
| **Training pipeline** | `training/` | Builds the model inputs, trains and evaluates models, and saves the chosen one | Offline, by the model owner |
| **Web application** | `app/` | A read API and a review UI that serve predictions and site records | Live, for reviewers |

The two applications meet in two places only: the database, and the saved
model in `artifacts/model/`. Training writes the model. The web application
reads it through `training/inference.py` and never trains.

```mermaid
flowchart LR
    S[Public source files] --> DB[(SQLite database)]
    subgraph data_build
        S
    end
    subgraph training
        DB --> I[Model inputs, one row per site]
        I --> T[Training and evaluation]
        T --> M[artifacts/model]
    end
    subgraph app
        DB --> API[Read API]
        M --> API
        API --> UI[Review UI]
    end
```

- **Data.** Colorado Energy and Carbon Management Commission (ECMC) site and
  well files, inspection records, and 2020 Census places. See
  [data layers](docs/DATA_LAYERS.md).
- **Model.** scikit-learn histogram gradient-boosted trees on
  [22 inputs](docs/MODEL_INPUTS.md).
- **Serving.** A standard-library Python server, described in the
  [API contract](API.md). It scores sites with the current model through
  `training/inference.py`.
- **UI.** A review queue, site lookup and detail, a map, charts, and an admin
  page for uploading new data. Plain JavaScript modules with no build step,
  served by the same server. See [the UI](app/ui/README.md).

## Set up

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run
these from the repository root. The lockfile uses Python 3.12, which uv
installs if it is missing.

```bash
uv sync --locked
uv run --locked python -B -m unittest discover -s tests -q
```

Dependencies are listed in `pyproject.toml` and pinned in `uv.lock`. `requirements.txt`
is an export of the same pinned versions for use without uv:
`pip install -r requirements.txt` on Python 3.12.

## Build the database

```bash
uv run --locked python -B data_build/build_research_db.py --phase all
uv run --locked python -B training/build_ml_dataset.py --output-dir artifacts/local_baseline
uv run --locked python -B training/inference.py --prepare
```

The first command is the data build. The other two add the model's tables and
inputs. This creates `data/amlp.sqlite` from the tracked source files. Allow about
seven minutes and 4.6 GiB. The `--prepare` step adds the inputs the current
model needs. The database is not stored in Git, and existing database files are
protected against overwrite. See
[rebuild details](docs/DATA_LAYERS.md#query-and-rebuild).

## Use the model

```bash
uv run --locked python training/inference.py 159818 312749   # chosen sites
uv run --locked python training/inference.py                 # all 2,263 open sites
```

Site `159818` returns **Medium**. Site `312749` has no official category.
From Python:

```python
import sys
sys.path.insert(0, "training")   # from the repository root
from inference import load_model, predict

model = load_model()                                    # once, at startup
rows = predict("data/amlp.sqlite", ["159818"], model)   # chosen sites
```

Each result has `location_id`, `model_version`, `predicted_category`,
`class_probabilities_uncalibrated` and `missing_features`. An unknown Location
ID raises `KeyError`.

`artifacts/model/` always holds the model to load. See
[saved models](artifacts/README.md).

## Run the read API

```bash
uv run --locked python app/server/serve_api.py --allow-origin http://localhost:5173
uv run --locked python app/server/check_api.py http://127.0.0.1:8080
```

The server reads `data/amlp.sqlite` read-only and listens on `127.0.0.1:8080`,
or `$PORT`. At startup it checks the database, the dataset and the model, and
answers `503` if a check fails. `--allow-origin` lets a development UI on
another port call it. `--static` serves the UI from the same address.
`--viewer-credentials` requires sign-in. Create that file with `--add-viewer`
and keep it outside Git. See the [API contract](API.md).

### Operator imports

An operator can sign in, upload a newer ECMC GIS pair (`OWP_SHP.ZIP`,
`WELLS_SHP.ZIP`) and publish it. The server rebuilds the model inputs, scores
every site with the same saved model and updates the review queue. Nothing
retrains. Create an operator account (keep the file outside Git), then start the
server with it:

```bash
uv run --locked python app/server/serve_api.py --add-operator ~/amlp-operators.json --user admin1
uv run --locked python app/server/serve_api.py --operator-credentials ~/amlp-operators.json \
    --allow-origin http://localhost:5173
```

Published snapshots, uploads and job records are kept in `data/serving/`. See
[What this release implements](API.md#what-this-release-implements) for the
routes, checks and limits.

## Repository layout

| Path | Contents |
| --- | --- |
| `data_build/` | Readers for each source format, the harmonized tables and the database build command |
| `training/` | Model inputs, training, evaluation, and `inference.py`, the entry point the web application calls |
| `training/research/` | Comparison rounds and one-off analyses. They produced the results and are not needed to run the app |
| `app/server/` | The read API server, sign-in, and the upload, re-scoring and publication of new data |
| `app/ui/` | The review UI, its tests and the tools that build its bundled data |
| `tests/` | Automated checks. Tests that need the database skip when it has not been built |
| `data/raw/` | Source files as downloaded, by publisher: `colorado_ecmc/`, `colorado_jbc/`, `colorado_cdphe/`, `us_census/`, `usgs/` |
| `data/interim/`, `data/processed/` | Extracted budget-briefing pages and the tables built from them |
| `data/reference/` | County boundaries and three site and well reference files the database build reads |
| `artifacts/` | [Saved models and results](artifacts/README.md). `artifacts/model/` is the current model |
| `docs/` | Results, model inputs, data layers, deployment and course material |
| `docs/archive/` | November working notes and early research, kept for the record |
| `archives/` | Material kept for the record: the [original project handoff](archives/README.md), an early proposal, and two early prototypes, Sam's [explorer](archives/prototypes/orphan_well_explorer/) and Janvi's [priority map](archives/prototypes/orphan_well_map_project/) |

## Documentation

| Topic | Start here |
| --- | --- |
| Results | [Results](docs/RESULTS.md), [model inputs](docs/MODEL_INPUTS.md), [improvement research](docs/research/MODEL_IMPROVEMENT.md) |
| Detailed evaluations | [Baseline models](docs/BASELINE_RESULTS.md), [19-input classifier](docs/CLASSIFIER_V2_RESULTS.md) |
| Data | [SQLite layers and rebuild](docs/DATA_LAYERS.md) |
| API and UI integration | [API contract](API.md), [OpenAPI examples](docs/openapi.json) |
| Hosting | [Deployment options](docs/DEPLOYMENT.md) |
| Course | [Requirements and dates](docs/course_requirements.md), [proposal](docs/proposals/Orphan_Well_Project_v5.docx), [proposal deck](docs/presentations/Orphan_Well_Priority_Ranking_Deck_v5.pptx) |
| History | [November working notes](docs/archive/) |

## AI tools used

- **scikit-learn** is the machine learning library: gradient-boosted trees,
  random forests, preprocessing and cross-validation. NumPy and Matplotlib
  support it.
- **Claude Code** (Anthropic) was used as a development assistant for writing
  and reviewing code, checking data joins, running the comparison rounds, and
  drafting documentation. Commits made with it are marked in the Git history
  where the author kept the marker. The team chose the experiments, made the
  decisions recorded in the research document, and reviewed the results.
