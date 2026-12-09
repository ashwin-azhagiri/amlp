# Midterm submission — frozen technical progress snapshot

Frozen at the user's request on2026-11-08 and designated the **midterm submission**.
The current deliverable is **only a progress video presentation**, not the final
application/report delivery. Presentation: [midterm deck](docs/presentations/Orphan_Well_Priority_Ranking_Midterm.pptx),
modeling segment slides7–9; [script](docs/presentations/MIDTERM_SCRIPT.md).
Research/model scope is closed for this snapshot. No further feature addition, model tuning, test evaluation or
artifact replacement is required to preserve this state.

## What currently works

A local, uv-managed modeling/prediction MVP learns Colorado's official site
priority score and Low/Medium/High category. Raw/harmonized/versioned ML data
are in SQLite. Both saved models use frozen latest_v1's eight original inputs:
NumPy scaled-sigmoid regression and sklearn random-forest classification.

2,250labeled sites;1,800development with three validation folds;450final test.
Fixed seed42, stratified categories, checked shared APIs and training-only
preprocessing.13unranked sites are kept for prediction only.

| Reportable result | Value | Evaluation basis |
|---|---:|---|
| Forest accuracy |64.89%| Original450-site held-out test |
| Forest macro F1 |0.645| Same original test |
| Forest High recall |60.40%|61of101High sites;6High→Low errors |
| Sigmoid score MAE / RMSE |8.83 /11.44points| Same original test |
| Median-score baseline MAE |11.38points| Same original test |
| Majority-category baseline accuracy |43.78%| Same original test |
| Derived19-feature boosted accuracy |71.67%| Exploratory development CV only |

**75% accuracy has not been reached.** Do not present71.67% as a held-out test
score or claim the current CLI uses that experimental model. The score-derived
category has9.9%High recall, so the direct classifier is the preferred category
output. Outputs from the two models can disagree and are labeled separately.
The original test has now been inspected; later tuning must not present reuse
as fresh independent evaluation.

## What is included but not promoted

- research_v1: derived19-feature candidate table and six development comparisons.
- population_v1: county-population feature for all2,250ranked sites, separately
  stored and not fitted into the saved models. Two county-code disagreements flagged.
- Proposed exponential town population potential at half-weight distances5/20km;
  explicitly **not implemented**. Other candidate/excluded ideas: [FEATURES.md](docs/FEATURES.md).

## Demo / technical handoff

```bash
uv sync --locked
uv run --locked python scripts/predict.py 159818
uv run --locked python scripts/predict.py 312749
uv run --locked python -B -m unittest discover -s tests -v
```

The second site is unranked and was not used in supervised training. Unknown IDs
return a clear error. Output separates official observations, predicted score,
classifier category, score-derived category, missing inputs and disagreement.
Probabilities are uncalibrated model estimates.

The repository includes a compact inference SQLite database with the ML feature,
target and split tables, alongside both saved models. Run from the repository
root with uv and access to PyPI on first setup.

```bash
uv sync --locked
uv run --locked python scripts/predict.py 159818 --database artifacts/submission_2026-11-08/data/inference.sqlite
```

Only load the locally produced trusted pickle artifact.
Original data/research warehouse stays in this project, separate from the small
inference extract. Use the documented source-ingestion workflow for full retraining.

## Later final-project work (not required for this midterm video)

The midterm submission is a progress video; recording/upload is not performed here.
The model is connected to a local prediction CLI. GUI/shared API integration,
a public repository, final report/slides and a demo video remain to be confirmed
or prepared by the team. The preserved explorer is not wired to these models.
This freeze does not imply the full course submission has been delivered.
The course deliverable reference is [docs/course_requirements.md](docs/course_requirements.md).

Emphasize limitations: current decision replication rather than independent
physical-risk prediction; sparse/incomplete features and unknown rank assignment
dates; no future-year validation; moderate High recall; coarse county context.
The result is a reproducible applied-ML baseline with transparent evaluation.

## Freeze and recovery

[submission_freeze.json](artifacts/submission_2026-11-08/submission_freeze.json)
records hashes of code, environment lock, documents, model/evaluation artifacts,
compact database and the original SQLite's ML logical contents/source catalog.
The4.5GiB original warehouse is not duplicated or repeatedly hashed wholesale.
Original model artifact hashes are checked against the evaluated results.

Preserve the manifest and evaluated artifacts. Give any later dataset, feature
set, or model run a new version. The freeze manifest and verification report
document the original snapshot, including the retired `submission_bundle.zip`.
The ZIP was removed because it contained copies of personal working notes.
Presentation files are recorded separately in
`docs/intake/2026-11-08_midterm_presentation.json`.

## Local Git midterm snapshot

On December 2, 2026, the user requested a local Git commit named `Midterm` for
the current working state. Its author and committer dates are intentionally set
to November 8, 2026 at noon America/New_York (`2026-11-08T12:00:00-05:00`). The
time is a date-only convention, not a reconstructed timestamp of the work.
This records the November 8 project milestone; the Git repository was created
later. This commit also includes these December 2 snapshot-administration notes.

Tracked material includes source code, tests, locked Python dependencies,
research and presentation documents, evaluated model artifacts, the compact
inference database, public raw downloads, original supplied inputs and the
original team handoff ZIP. See the [archive index](archives/README.md) for the
current locations and ZIP recovery.
The roughly 4.6 GiB `data/amlp.sqlite` warehouse stays on disk and is excluded
from Git, along with its sidecars, `.venv`, Python caches and browser sessions.
The personal root `HANDOFF.md` and `PLAN.md` live outside Git. The model and
inference data remain available directly in the repository.

The [second teammate's priority map](apps/orphan_well_map_project/README.md)
arrived after the original freeze and was added as a backdated Midterm follow-up.
The verified extracted files remain in `apps/`. The map ships its own browser
model and training results, which are separate from the frozen `latest_v1` evaluation.
