# Colorado orphan-site priority classification

CS 590 team project: investigate whether supervised learning can approximate
Colorado's official Low / Medium / High orphan-site priorities from well and
regulatory information. The intended core is an explainable classifier and its
data/backend service; a geographic explorer is an optional supporting feature.

The midterm snapshot is complete. The next release adds a site review queue
with predicted Low/Medium/High categories and official categories where available.
Operators can refresh or upload source data to update the queue. Use the
[roadmap](ROADMAP.md) and [API contract](API.md) to coordinate model, backend,
and UI work.

[Updated presentation](docs/presentations/Orphan_Well_Priority_Ranking_Midterm.pptx)
adds slides7–9 after the original proposal slide6;
[modeling script](docs/presentations/MIDTERM_SCRIPT.md) targets about2–2.5minutes.
See [SUBMISSION.md](SUBMISSION.md) for the frozen midterm and how to run it.
[FEATURES.md](FEATURES.md) records feature decisions and planned exponential
population additions.
The agreed models are scaled-sigmoid score regression and random-forest
Low/Medium/High classification, trained on the same clean site dataset.
Both models are trained; a local prediction CLI is available. GUI/hosted API integration is pending.
The working data store is [data/amlp.sqlite](data/amlp.sqlite), with complete,
verified raw, harmonized and versioned ML layers.
See [DATA_LAYERS.md](DATA_LAYERS.md).

Results and commands: [MVP_RESULTS.md](docs/MVP_RESULTS.md).

```bash
uv run --locked python scripts/predict.py 159818
```

Follow-up: [feature audit and development-only improvement experiments](docs/FEATURE_AUDIT_AND_NEXT_EXPERIMENTS.md).

Start here:

- [RESEARCH_PLAN.md](RESEARCH_PLAN.md): every user request, progress and open leads.
- [DATA_LAYERS.md](DATA_LAYERS.md): SQLite raw, harmonized and ML layers.
- [Latest snapshot findings](docs/latest_model_feasibility.md): score bands,
  current cohort, distribution and deliberately small first-model scope.
- [Latest feasibility report](docs/site_priority_feasibility_2026-11-08.md):
  target grain, feature coverage and historical-data findings.
- [Course requirements](docs/course_requirements.md): deliverables and source caveats.
- [ROADMAP.md](ROADMAP.md): target architecture, parallel workstreams and final delivery.
- [API.md](API.md): UI/backend contract with machine-readable examples.
- [DEPLOYMENT.md](DEPLOYMENT.md): demo hosting, student credits and verification.

## Workspace map

| Location | Contents |
|---|---|
| `docs/proposals/` | Current supplied v5 proposal |
| `docs/presentations/` | Current supplied v5 slide deck |
| `docs/research/` | Supplied historical budget-briefing link index |
| `docs/intake/` | File preservation manifests, source hashes and bounded audits |
| `docs/*.md`, `docs/*checks.json` | Earlier research and the new feasibility report |
| `data/raw/` | Newly acquired official GIS, annual production and budget PDFs |
| `data/interim/` | Extracted PDF page text for review/reproduction |
| `data/processed/feasibility_2026-11-08/` | Official targets, crosswalks and feature availability audits |
| `scripts/` | Source ingestion/audits, ML dataset build, training and prediction CLI |
| `apps/orphan_well_explorer/` | Preserved candidate explorer, not the training dataset |
| `apps/orphan_well_map_project/` | Second teammate's priority map and browser-model experiment |
| `archives/incoming/` | Original teammate app ZIPs |
| `orphan_well_project_handoff/` | Preserved historical handoff, original data, code and earlier documents |

The root `proposal.txt` and original handoff ZIP remain in place as historical
artifacts. `pkg-amlp` was removed after all four incoming files and 13 extracted
app files were hash-verified. The local Git snapshot includes the public raw
inputs; the rebuildable warehouse, Python environment and browser sessions are
excluded. See [SUBMISSION.md](SUBMISSION.md) for snapshot scope and dating.

## Python environment

Use `uv` for Python and module management. The project targets Python 3.12;
`.python-version` selects it and `uv.lock` records exact dependency versions.
Install into the isolated `.venv` and run the existing checks:

```bash
uv sync --locked
uv run --locked python -B -m unittest discover -s tests -v
```

Direct dependencies are NumPy, Matplotlib and scikit-learn. Sigmoid regression
will follow Homework 1's NumPy gradient-descent pattern; the classifier uses
scikit-learn. See [course setup evidence](docs/course_modeling_setup.md).
Use `uv add`/`uv remove` for dependency changes; keep the resulting lockfile.

## Database workflow

New data work should use the SQLite raw/harmonized layers. The older CSV/JSON
audits remain reproducible evidence. See the [warehouse rebuild steps](DATA_LAYERS.md#query-and-rebuild)
to generate SQLite and the evaluated ML tables from the tracked inputs, and
[sql/research_queries.sql](sql/research_queries.sql) for query examples.

## Reproduce the earlier research checks

Run from this directory using Python 3; these audit scripts add no dependencies:

```bash
uv run --locked python scripts/extract_priority_targets.py
uv run --locked python scripts/audit_site_feasibility.py
uv run --locked python scripts/extract_priority_targets.py --briefing-fy 2022-23
uv run --locked python scripts/audit_site_feasibility.py --targets data/processed/feasibility_2026-11-08/fy2022_23_priority_targets.csv --output-dir data/processed/feasibility_2026-11-08/historical_2021
```

The extractor consumes preserved layout text. The PDF-to-text research step used
an existing cached pypdf 6.15.0; no package was installed. Detailed production-audit
commands and temporal limitations are in the feasibility report. Generated
availability CSVs are research artifacts, not approved training inputs.

The optional explorer's own [README](apps/orphan_well_explorer/README.md) describes
its existing runtime requirements. Its original source and requirements were
preserved; the app has not been launched or browser-tested in this research pass.
