# Colorado Orphan Site Priority — Development Roadmap

The application helps reviewers decide which open orphan sites to examine next.
It combines published Colorado Energy and Carbon Management Commission (ECMC)
priorities, provisional model categories, and dated evidence about wells and
inspections. The primary workflow is to find a site that needs review, inspect
its record, and compare the official category with the model's suggestion.

## Current state

As of December 9, the project has a reproducible SQLite data pipeline, a
selected model, a read API and import staging on `main`. The snapshot contains
2,263 open sites, including 13 without a published category.

- **Model.** The current model is the 22-input boosted-tree classifier in
  `artifacts/model/`. See [results](docs/RESULTS.md).
- **API.** The read API serves the November snapshot. It still loads the
  baseline forest from `artifacts/latest_v1`. Moving it to the current model
  through `training/inference.py` is open.
- **UI.** The review UI is on the `frontend` branch and not yet on `main`.
- **Refresh.** Import staging is on `main`. Publication of a refreshed
  snapshot is on the `sam/admin-refresh` branch.

See [data layers](docs/DATA_LAYERS.md).

## Training freeze and refresh data

**The November 8, 2026 snapshot is the fixed training and evaluation
baseline for this release.** Use its cohort, official labels, data cutoff, and
stored splits when evaluating candidate models. A candidate can use a new feature
set derived from those preserved inputs. Keep the saved baseline model and results
available for comparison.

Start the demo on the November serving snapshot. Use Sam's December extract as
a separately versioned refresh input for inference only. Rebuild the serving
features and score the refreshed sites with the same fitted model used before
the import. Keep December records and labels out of training, tuning, and
model selection for this release. This lets the demo show how updated source
data changes the inventory and review queue while the model stays fixed.

## First-release scope

| Feature | Expected behavior |
| --- | --- |
| **Review queue** | Flag open sites with no official priority, new entries in the inventory, or material source changes. Show the review reason, predicted category, and remaining wells where known. Sort High, Medium, Low, then unknown prediction, using Location ID as the tie breaker. |
| **Site search and detail** | Look up sites by ECMC Location ID. Separate the official category from the model suggestion. Show the data snapshot, wells remaining, inspection history summaries, and the source record where available. Show missing evidence explicitly. |
| **Maps and charts** | Use the public site-summary export to build filters, counts, and maps from the same snapshot as the queue. Sites with ambiguous coordinates remain available through the list and search. |
| **Refresh and upload (later milestone)** | Let an authenticated updater fetch configured ECMC sources or upload approved exports. Show job progress, validate the data, and update the queue when a new snapshot is published. |
| **Classroom access** | Provide viewer access. Once refresh is integrated, provide updater access and a labeled demo tab to try a sample import and restore the baseline. |

The model supports human review of sites in the ECMC inventory. Scoring arbitrary
new feature inputs and editing official records are outside the first release.

## Architecture

```mermaid
flowchart LR
    A[Preserved source files] --> B[Harmonized SQLite warehouse]
    B --> C[Offline training and evaluation]
    C --> D[Versioned model and feature contract]
    E[ECMC refresh or operator upload] --> F[Validate and stage sources]
    F --> G[Build features and score sites]
    D --> G
    G --> H[Publish active data snapshot in full SQLite database]
    H --> I[Python read API]
    I --> J[Queue, maps, charts, and site detail]
```

The model release and serving snapshot are versioned independently. The Python
service reads the full `data/amlp.sqlite` database, including the raw, harmonized,
and ML layers. The UI uses a stable JSON contract. Each teammate builds the
database locally from tracked inputs. The deployed backend hosts one shared
database. Imports run outside the request path. Readers continue to use the
current snapshot until a validated replacement is published.

The [API contract](API.md) defines request and response behavior. The
[OpenAPI examples](docs/openapi.json) can serve as frontend fixtures. The
[import handoff](API.md#internal-import-handoff) defines the staged artifact
passed from ingestion to scoring. [Onboarding](ONBOARDING.md#python-setup)
records the shared Python 3.12 and `uv` setup.

## Workstreams and deliverables

| Owner | Workstream | First deliverable | Integration check |
| --- | --- | --- | --- |
| **Janvi** | Frontend | Build the review queue and site detail against OpenAPI examples. Use the site export for maps and charts. | The same client can use mocks and the live API. Ranked, unranked, and missing-data cases display correctly. |
| **Sam** | Backend | Build the Python server and read API using the full November database and saved forest. Query site records, coordinates, wells, inspections, and model features for search, predictions, export, and readiness. | API predictions match the saved CLI, maps use the November coordinates, and all views use the same snapshot. |
| **Ashwin** | Model | Develop features, train and evaluate on the frozen November data, and package the selected classifier with its feature schema and reference predictions. | The model bundle reloads and reproduces the reference predictions on the matching SQLite data. |

See [onboarding](ONBOARDING.md) for setup and development checks.

The frontend can reuse views from [Sam's explorer](archives/prototypes/orphan_well_explorer/README.md)
and [Janvi's priority map](archives/prototypes/orphan_well_map_project/README.md). Both packages
use inventories that differ from the serving cohort. Join reusable details by
ECMC Location ID and use the API catalog to determine which sites are in scope.

## Milestones

### 1. Baseline API and frontend integration

Serve the November snapshot with the saved forest. Janvi can develop the initial
UI against mocks while the read service is built. Connect the API and verify a
ranked site, an unranked site, an unknown ID, and a site without a usable map pin.
Model evaluation can proceed in parallel. The November snapshot is sufficient
to complete the first API and UI integration.

### 2. Model evaluation and selection

**Evaluation done December 9. Serving is open.** The 19-input boosted classifier
scored 72.67% on the 450-site holdout against 64.89% for the saved forest, with
fewer High-priority errors. Three further rounds added town distance and
surface ownership, giving the current 22-input model at 73.26% in development
cross-validation. See [results](docs/RESULTS.md) and the
[improvement research](docs/research/MODEL_IMPROVEMENT.md).

Still to do: the server loads the current model from `artifacts/model/` and
passes the same API checks.

### 3. Data refresh and snapshot publication

The [refresh and upload contract](API.md#refresh-and-upload-contract)
describes the job flow for this milestone. Refresh is built around a **model
release contract** so the model, the refresh pipeline, and the UI can change in
parallel. The model release declares what the model needs and what to display.
The backend fetches, builds, scores, and publishes from that declaration. The UI
renders what the API reports. A new feature or display attribute then needs a
new model release, not changes to backend or UI code. A new kind of source file
is the exception: it needs a backend source adapter.

#### Model release contract

Each model release folder, such as `artifacts/model/`, includes a
`model_release.json` that extends its `feature_contract.json`.

| Field | Contents |
| --- | --- |
| `contract_schema` | Version of this format. The backend refuses versions it does not support. |
| `model_version`, `model` | Release name, model file, SHA-256, and label order |
| `features` | Ordered inputs, numeric and categorical lists, and definitions, as in `feature_contract.json` |
| `builder` | `entrypoint` as `module:function` and the builder version |
| `requires_sources` | Source kinds the builder reads, such as `gis_owp`, `gis_wells`, and `inspections`. This decides what a refresh fetches and what an upload must include. |
| `display` | Attributes to show, each with `key`, `label`, `unit`, `group`, and `export` |
| `change_fields` | Fields that count as a material change for the review queue, from the `SiteChange` field list in the API |

The builder computes features for any published snapshot with one signature:

```python
def build_for_snapshot(db, snapshot_id, as_of, inspections_as_of):
    """Yield one row per open site:
    {"location_id", "values": {feature: value}, "display": {key: value},
     "provenance": {...}, "quality_flags": [...]}"""
```

It reads only the harmonized tables for `snapshot_id`. It never writes training
tables and never reads labels or scores. Rebuilding the November snapshot with
the builder must reproduce the release's `feature_values_sha256` exactly. This
check shows that serving computes the same features the model was trained on.

#### Backend behavior

- **Startup check.** At startup, and again before each publication, the
  backend checks:
  - the contract version and the model checksum
  - that the builder imports
  - that every `requires_sources` kind has an adapter
  - that every `display` key is produced by the builder
  - the November parity check, and agreement with `training/predict.py` on
    reference sites
- **Source adapters.** Each source kind is a small adapter with `fetch`,
  `validate`, and `load` steps, registered by name. The GIS pair adapters reuse
  the validation and comparison from the import handoff.
- **Publication.** Each published snapshot is stored as rows keyed by
  `snapshot_id` in the full database, with an active pointer and the previous
  snapshot kept. Publishing, rollback, and restoring the November baseline only
  move the pointer. Pointing the server at a different model release re-scores
  the active snapshot as a new published version.

#### API additions

These extend the [OpenAPI contract](docs/openapi.json). Existing fields are
unchanged, so current UI work keeps working.

- **Site `attributes`.** Each site gets a list of
  `{key, label, value, unit, group}` built from the release's `display`
  entries. Site detail returns all of them. The export returns those marked
  `export`. The UI formats each value by `unit` and groups the values by
  `group`, without naming individual attributes.
- **`GET /api/v1/admin/sources`.** Returns the upload fields the active release
  requires, with labels and whether each needs an as-of date. The operator form
  is built from this list.
- **`POST /api/v1/admin/restore`.** Republishes the November baseline for the
  demo tab, as an operator-only job.

#### Ownership

| Owner | Delivers | Integration check |
| --- | --- | --- |
| **Ashwin** | `model_release.json` for the served release and `build_for_snapshot` for its features. Decide the inference cutoff (below). | Rebuilding November reproduces `feature_values_sha256`, and the release passes the backend startup check. |
| **Sam** | The JSON Schema for `model_release.json` and its validator, the source adapters, the job runner with operator routes, snapshot publication and rollback, `attributes` in the read API, and the OpenAPI update. A `latest_v1` builder wraps `build_ml_dataset.py` until Ashwin's builder is ready. | A December import publishes a new snapshot with the same model version. A failed, repeated, or stale import leaves the active snapshot unchanged. Restart keeps the active snapshot and job history. |
| **Janvi** | Site detail renders `attributes` by group and unit. The operator screen builds its upload form from the sources route, follows job status to completion, shows the added, removed, changed, and review counts, and restores the baseline. | A new display attribute in the release appears without UI code changes. Viewers keep browsing while a job runs, and public visitors cannot start jobs. |

Work order: Sam drafts the JSON Schema and the OpenAPI additions, and Ashwin and
Janvi review them. After that, the three pieces proceed in parallel against
the agreed contract, and the first integration uses `latest_v1`.

**Open decision (Ashwin): the inference cutoff when only the GIS files change.**
Inspection features are counted up to the cutoff date. If the cutoff moves to
the GIS date while the inspection extract stays the same, every site's
inspection recency grows, and predictions can change without new inspections.
The alternative is to keep inspection features at their extract's cutoff until
a newer extract is imported.

Use Sam's December source for the first import pilot after verifying its format
and cutoff. A separate December 6 GIS comparison identified nine entrants and 19
continuing sites with changed remaining-well counts. Use the last verified
inspection extract until an updated source has been validated. Check that one
successful import publishes a new serving snapshot and updates the review queue
with the same model version. Verify that viewers can browse while the job runs
and that failed or duplicate imports preserve the active data.

### 4. Classroom deployment and final delivery

Host the UI and API at one HTTPS URL. Rehearse with viewer and updater access,
a small sample upload, a changing review queue, and a reset to the baseline.
Use a persistent Dev Tunnel for a scheduled live demo or a small VM for a longer
test window. Verify access, concurrent reads, restart recovery, and rollback.
Follow the [deployment plan](docs/DEPLOYMENT.md#classroom-demo-tunnel-and-access)
and the [course deliverables](docs/course_requirements.md).

## Future work

- Verify repeatable access to current inspection exports and consider scheduled
  updates.
- Reserve a fresh evaluation cohort and expand historical coverage where the
  features can be reconstructed at the time of the official labels.
- Spill volumes, complaint records and habitat or water layers, which are
  public and not yet used. See the
  [improvement research](docs/research/MODEL_IMPROVEMENT.md#next).
- Adopt a shared database service if the application needs several hosts or
  concurrent writes.
