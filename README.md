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
| Midterm random forest | 8 | 64.89% on 450 held-out sites |
| Boosted-tree classifier | 19 | 72.67% on the same held-out sites |
| **Current model** | 22 | 73.26% in development cross-validation, not yet scored on the held-out sites |

Always answering Medium would score 43.78%. The goal was 75% and it was not
reached. See [results](docs/RESULTS.md) for what each figure means, the
High-priority error counts and the limits.

## How it works

```mermaid
flowchart LR
    A[Public source files] --> B[SQLite database: raw and harmonized tables]
    B --> C[One row of inputs per site]
    C --> D[Training and evaluation]
    D --> E[Saved model in artifacts/model]
    C --> F[Inference]
    E --> F
    F --> G[Python read API]
    G --> H[Review UI]
```

- **Data.** Colorado Energy and Carbon Management Commission (ECMC) site and
  well files, inspection records, and 2020 Census places. See
  [data layers](docs/DATA_LAYERS.md).
- **Model.** scikit-learn histogram gradient-boosted trees on
  [22 inputs](docs/MODEL_INPUTS.md).
- **Serving.** A standard-library Python server, described in the
  [API contract](API.md). It currently serves the Midterm forest. Moving it to
  the current model is in progress.
- **UI.** A review queue, site detail, maps and charts. It is being merged
  from the `frontend` branch.

## Set up

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run
these from the repository root. The lockfile uses Python 3.12.

```bash
uv sync --locked
uv run --locked python -B -m unittest discover -s tests -q
```

Dependencies are listed in `pyproject.toml` and pinned in `uv.lock`.

## Build the database

```bash
uv run --locked python -B scripts/build_research_db.py --phase all
uv run --locked python -B scripts/build_ml_dataset.py --output-dir artifacts/local_baseline
uv run --locked python -B scripts/inference.py --prepare
```

This creates `data/amlp.sqlite` from the tracked source files. Allow about
seven minutes and 4.6 GiB. The `--prepare` step adds the inputs the current
model needs. The database is not stored in Git, and existing database files are
protected against overwrite. See
[rebuild details](docs/DATA_LAYERS.md#query-and-rebuild).

## Use the model

```bash
uv run --locked python scripts/inference.py 159818 312749   # chosen sites
uv run --locked python scripts/inference.py                 # all 2,263 open sites
```

Site `159818` returns **Medium**. Site `312749` has no official category.
From Python:

```python
from inference import load_model, predict

model = load_model()                                    # once, at startup
rows = predict("data/amlp.sqlite", ["159818"], model)   # chosen sites
```

`artifacts/model/` always holds the model to load. See
[saved models](artifacts/README.md).

## Run the read API

```bash
uv run --locked python scripts/serve_api.py --allow-origin http://localhost:5173
uv run --locked python scripts/check_api.py http://127.0.0.1:8080
```

The server reads `data/amlp.sqlite` read-only and listens on `127.0.0.1:8080`,
or `$PORT`. At startup it checks the database, the dataset and the model, and
answers `503` if a check fails. `--allow-origin` lets a development UI on
another port call it. `--viewer-credentials` requires sign-in. See the
[API contract](API.md).

## Repository layout

| Path | Contents |
| --- | --- |
| `scripts/` | The pipeline: database build, model inputs, training, inference, the API server and import staging |
| `scripts/research/` | Comparison rounds and one-off analyses. They produced the results and are not needed to run the app |
| `tests/` | Automated checks. Tests that need the database skip when it has not been built |
| `data/raw/` | Source files as downloaded, by publisher: `colorado_ecmc/`, `colorado_jbc/`, `colorado_cdphe/`, `us_census/`, `usgs/` |
| `data/interim/`, `data/processed/` | Extracted budget-briefing pages and the tables built from them |
| `artifacts/` | [Saved models and results](artifacts/README.md). `artifacts/model/` is the current model |
| `docs/` | Results, model inputs, data layers, deployment and course material |
| `docs/archive/` | November working notes and early research, kept for the record |
| `apps/` | Two early prototypes: Sam's [explorer](apps/orphan_well_explorer/) and Janvi's [priority map](apps/orphan_well_map_project/). The database build reads four reference files from the explorer |
| `archives/` | The [original project handoff](archives/README.md) and an early proposal |

## Documentation

| Topic | Start here |
| --- | --- |
| Results | [Results](docs/RESULTS.md), [model inputs](docs/MODEL_INPUTS.md), [improvement research](docs/research/MODEL_IMPROVEMENT.md) |
| Detailed evaluations | [Midterm models](docs/MVP_RESULTS.md), [19-input classifier](docs/CLASSIFIER_V2_RESULTS.md) |
| Data | [SQLite layers and rebuild](docs/DATA_LAYERS.md) |
| Team setup and roles | [Onboarding](ONBOARDING.md), [roadmap](ROADMAP.md) |
| API and UI integration | [API contract](API.md), [OpenAPI examples](docs/openapi.json) |
| Hosting | [Deployment options](docs/DEPLOYMENT.md) |
| Course | [Requirements and dates](docs/course_requirements.md), [proposal](docs/proposals/Orphan_Well_Project_v5.docx), [Midterm deck](docs/presentations/Orphan_Well_Priority_Ranking_Midterm.pptx) |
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
