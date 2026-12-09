# Colorado Orphan Site Priority — Development Roadmap

The application helps reviewers decide which open orphan sites to examine next.
It combines published Colorado Energy and Carbon Management Commission (ECMC)
priorities, provisional model categories, and dated evidence about wells and
inspections. The primary workflow is to find a site that needs review, inspect
its record, and compare the official category with the model's suggestion.

## Current state

The November baseline includes a reproducible SQLite data pipeline, trained
models, evaluation results, and a working prediction CLI. The snapshot contains
2,263 open sites, including 13 without a published category. The saved forest
provides the first serving baseline. The HTTP service, connected UI, and import
workflow are planned. See [baseline results](docs/MVP_RESULTS.md) and
[data layers](DATA_LAYERS.md).

## Training freeze and refresh data

**The November 8, 2026 Midterm snapshot is the fixed training and evaluation
baseline for this release.** Use its cohort, official labels, data cutoff, and
stored splits when evaluating candidate models. A candidate can use a new feature
set derived from those preserved inputs. Keep the saved Midterm model and results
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
| **Refresh and upload** | Let an authenticated updater fetch configured ECMC sources or upload approved exports. Show job progress, validate the data, and update the queue when a new snapshot is published. |
| **Classroom access** | Provide viewer and updater accounts. A labeled demo tab lets an updater try a sample import and restore the baseline within the demo environment. |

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
    G --> H[Publish compact serving snapshot]
    H --> I[Python read API]
    I --> J[Queue, maps, charts, and site detail]
```

The model release and serving snapshot are versioned independently. The Python
service reads the active compact SQLite release, and the UI uses a stable JSON
contract. Imports run outside the request path. Readers continue to use the
current snapshot until a validated replacement is published.

The [API contract](API.md) defines request and response behavior. The
[OpenAPI examples](docs/openapi.json) can serve as frontend fixtures. The
[import handoff](API.md#internal-import-handoff) defines the staged artifact
passed from ingestion to scoring. [README.md](README.md#python-environment)
records the shared Python 3.12 and `uv` setup.

## Workstreams and deliverables

| Owner | Workstream | First deliverable | Integration check |
| --- | --- | --- | --- |
| **Janvi** | Frontend | Build the review queue and site detail against OpenAPI examples. Use the site export for maps and charts and the job examples for refresh progress. | The same client can use mocks and the live API. Ranked, unranked, changed, and missing-data cases display correctly. |
| **Sam** (proposed) | Data ingestion and refresh | Compare the November inventory with a newer ECMC GIS pair and produce the staged inputs and change report. Implement the authenticated refresh and upload job flow using the import handoff. | Valid imports identify new, removed, and changed sites. Duplicate or invalid imports leave the existing release available. |
| **Ashwin** | Model and serving API | Serve site search, predictions, export, and readiness from the saved forest and compact November SQLite data. Maintain the shared feature builder, model evaluation, and release loading. | API predictions match the saved CLI. The API accepts a compatible new snapshot and retains the last valid release when validation fails. |

The frontend can reuse views from [Sam's explorer](apps/orphan_well_explorer/README.md)
and [Janvi's priority map](apps/orphan_well_map_project/README.md). Both packages
use inventories that differ from the serving cohort. Join reusable details by
ECMC Location ID and use the API catalog to determine which sites are in scope.

## Milestones

### 1. Baseline API and frontend integration

Serve the November snapshot with the saved forest. Janvi can develop the initial
UI against mocks while the read service is built. Connect the API and verify a
ranked site, an unranked site, an unknown ID, and a site without a usable map pin.
This milestone can ship before the import worker is ready.

### 2. Data refresh and snapshot publication

Use Sam's December source for the first import pilot after verifying its format
and cutoff. A separate December 6 GIS comparison identified nine entrants and 19
continuing sites with changed remaining-well counts. Use the last verified
inspection extract until an updated source has been validated. Check that one
successful import publishes a new serving snapshot and updates the review queue
with the same model version. Verify that viewers can browse while the job runs
and that failed or duplicate imports preserve the active data.

### 3. Model evaluation and selection

Reproduce development cross-validation for the 19-feature boosted candidate.
Compare it with the saved forest on the same previously inspected 450-site
holdout. Report accuracy, macro F1, High recall, severe errors, and results by
remaining-well status. Promote the candidate if the comparison supports it and
its versioned serving release passes the same API checks. See
[development results](docs/FEATURE_AUDIT_AND_NEXT_EXPERIMENTS.md).

### 4. Classroom deployment and final delivery

Host the UI and API at one HTTPS URL. Rehearse with viewer and updater access,
a small sample upload, a changing review queue, and a reset to the baseline.
Use a persistent Dev Tunnel for a scheduled live demo or a small VM for a longer
test window. Verify access, concurrent reads, restart recovery, and rollback.
Follow the [deployment plan](DEPLOYMENT.md#classroom-demo-tunnel-and-access)
and the [course deliverables](docs/course_requirements.md).

## Future work

- Verify repeatable access to current inspection exports and consider scheduled
  updates.
- Reserve a fresh evaluation cohort and expand historical coverage where the
  features can be reconstructed at the time of the official labels.
- Evaluate population and proximity features and other candidates in the
  [feature register](FEATURES.md).
- Adopt a shared database service if the application needs several hosts or
  concurrent writes.
