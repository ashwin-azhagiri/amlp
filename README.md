# Colorado orphan-site priority classification

This CS 590 project tests whether a model can approximate Colorado's official
Low, Medium, and High priorities for open orphan sites. The application will help
reviewers compare a model suggestion with the official priority and the underlying
well and inspection data.

The frozen November baseline includes a trained classifier, a score regression
experiment, and a local prediction command. The team is building the read API
and UI while evaluating the next classifier. See the [roadmap](ROADMAP.md) for
current milestones, including the later data refresh.

## Set up local development

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run
these commands from the repository root. The lockfile uses Python 3.12.

```bash
uv sync --locked
uv run --locked python -B -m unittest discover -s tests -q
uv run --locked python -B scripts/build_research_db.py --phase all
uv run --locked python -B scripts/build_ml_dataset.py --output-dir artifacts/local_baseline
uv run --locked python -B scripts/inference.py --prepare
uv run --locked python scripts/inference.py 159818
```

The `--prepare` step adds the derived inputs the current model needs and is
part of building the database. The sample site returns **Medium**. Build the full `data/amlp.sqlite` database for
backend and UI development so the API can read site records, coordinates, wells,
inspections, and model features together. Run these build commands on a fresh
checkout. Existing database files and dataset versions are protected against
overwrite. See [onboarding](ONBOARDING.md#build-the-application-database) and
[rebuild details](docs/DATA_LAYERS.md#query-and-rebuild). The generated database
is excluded from Git.

## Run the read API

The [v1 read API](API.md) serves the November snapshot from the full
`data/amlp.sqlite` (read-only) with the saved forest in `artifacts/latest_v1`.
Build the database first (see above). The server uses only the standard library
and listens on `127.0.0.1:8080` (or `$PORT`).

```bash
uv run --locked python scripts/serve_api.py --allow-origin http://localhost:5173
uv run --locked python scripts/check_api.py http://127.0.0.1:8080
```

At startup it checks the database pipeline state, the frozen `latest_v1`
dataset, the model checksum and feature contract, and compares sample sites with
`scripts/predict.py`. If a check fails, `/healthz` and the API answer `503`, or
the server uses `--fallback-database` (and `--fallback-model-dir`) when given.
`--allow-origin` lets a development UI on another port call the API. `--static`
serves a built UI and `--viewer-credentials` requires sign-in (create the file
with `--add-viewer` and keep it outside Git).

### Operator imports

An operator can sign in, upload a newer ECMC GIS pair (`OWP_SHP.ZIP`,
`WELLS_SHP.ZIP`) and publish it. The server rebuilds the model inputs, scores
every site with the same saved model and updates the review queue. Nothing
retrains. Create an operator account (keep the file outside Git), then start the
server with it:

```bash
uv run --locked python scripts/serve_api.py --add-operator ~/amlp-operators.json --user admin1
uv run --locked python scripts/serve_api.py --operator-credentials ~/amlp-operators.json \
    --allow-origin http://localhost:5173
```

Published snapshots, uploads and job records are kept in `data/serving/`. See
[What this release implements](API.md#what-this-release-implements) for the
routes, checks and limits.

## Find project materials

| Topic | Start here |
| --- | --- |
| Team setup and roles | [Onboarding](ONBOARDING.md) and [roadmap](ROADMAP.md) |
| Backend and frontend integration | [API contract](API.md) and [OpenAPI examples](docs/openapi.json) |
| Data and reproducibility | [SQLite layers and rebuild](docs/DATA_LAYERS.md) and [site feasibility](docs/site_priority_feasibility_2026-11-08.md) |
| Training and evaluation | [Baseline results](docs/MVP_RESULTS.md), [19-input classifier results](docs/CLASSIFIER_V2_RESULTS.md), [feature register](docs/FEATURES.md), and [candidate experiments](docs/FEATURE_AUDIT_AND_NEXT_EXPERIMENTS.md), and [model improvement research](docs/research/MODEL_IMPROVEMENT.md) |
| Research history | [Research ledger](docs/research/RESEARCH_PLAN.md), [early project ideas](docs/research/early-exploration/), and [source and verification records](docs/intake/) |
| Course deliverables | [Course requirements](docs/course_requirements.md), [v5 proposal](docs/proposals/Orphan_Well_Project_v5.docx), [midterm results](docs/MVP_RESULTS.md), [deck](docs/presentations/Orphan_Well_Priority_Ranking_Midterm.pptx), and [script](docs/presentations/MIDTERM_SCRIPT.md) |
| Hosting | [Deployment options](docs/DEPLOYMENT.md) |

## Repository layout

| Directory | Contents |
| --- | --- |
| `apps/` | Sam's [explorer](apps/orphan_well_explorer/) and Janvi's [priority map](apps/orphan_well_map_project/), the two existing prototypes |
| `scripts/`, `sql/`, `tests/` | Data and model commands, research queries, and automated checks |
| `data/` | Official downloads in `raw/`, extracted pages in `interim/`, and derived data in `processed/` |
| `artifacts/` | Saved models and evaluation outputs |
| `docs/` | Data, model, deployment, research, and course references |
| `archives/` | [Original handoff and earlier proposal](archives/README.md), including supplied raw inputs used in the SQLite rebuild |

## Reproduce the earlier research checks

Run the target extractor before its corresponding feasibility audit. The
historical 2021 audit uses the July 2021 table from the FY2022–23 briefing.

```bash
uv run --locked python scripts/extract_priority_targets.py
uv run --locked python scripts/audit_site_feasibility.py
uv run --locked python scripts/extract_priority_targets.py --briefing-fy 2022-23
uv run --locked python scripts/audit_site_feasibility.py --targets data/processed/feasibility_2026-11-08/fy2022_23_priority_targets.csv --output-dir data/processed/feasibility_2026-11-08/historical_2021
```

The extractor uses preserved PDF layout text. The [feasibility report](docs/site_priority_feasibility_2026-11-08.md)
records the source cutoffs and which outputs were used for research.
