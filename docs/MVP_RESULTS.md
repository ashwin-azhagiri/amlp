# Midterm model results

Implemented 2026-11-08 for the Midterm snapshot. This records the eight-input
forest and the score experiment as they stood then. Later models are in
[results](RESULTS.md).

## Data and evaluation

Canonical store: `data/amlp.sqlite`. Version `latest_v1` has 2,263 feature rows,
2,250 official score/category targets, and 13 unranked prediction-only sites.
The source is the November 2026 GIS operational cohort, not the July 2025 annual
table. Raw/harmonized data were preserved. Source assignment dates are unknown.

Eight inputs: remaining wells, distinct linked well count, oldest well age,
median measured/vertical depth, predominant well class, inspection recency and
three-year inspection count. Optional condition features were omitted rather
than assign unverified semantics. Physical attributes use current GIS; inspections
use directly attributed dated events through November 8. Counts without known
history remain missing. There are 108 sites with all physical attributes missing;
vertical depth is missing for 1,646 scored sites. Missingness is imputed with
indicators inside training folds. A source remaining/total-well inconsistency
was set to missing, four invalid measured-depth and 433 invalid vertical-depth
observations were flagged. No site was dropped for incomplete predictors.

Depth units follow the earlier documented GIS metadata audit (feet); the current
ZIP does not include its own XML unit annotation. Observed site medians range
47–18,535 ft measured and 876–10,910 ft vertical. Unit provenance, missingness,
flags and aggregation lineage are in the generated dictionary/QA.

Fixed seed 42: 1,800 development sites, three stratified validation folds, and
450 final test sites (152 Low,197 Medium,101 High). Shared-API grouping was checked;
no current cohort sites shared an API. Test data did not select model settings.
Preprocessing is fitted only on each training fold. Final pipelines train on
all development sites; they have not subsequently been refit on test sites.

## Results on the untouched test partition

| Approach | Score MAE | Score RMSE | Category accuracy | Macro F1 | High recall |
|---|---:|---:|---:|---:|---:|
| Training-median score baseline | 11.38 | 13.82 | — | — | — |
| Scaled-sigmoid regression | **8.83** | **11.44** | 47.1% after banding | 0.357 | 9.9% |
| Training-majority category baseline | — | — | 43.8% | 0.203 | 0% |
| Random-forest classifier | — | — | **64.9%** | **0.645** | **60.4%** |

**Use the direct classifier for category output.** Score regression is a coarse
estimate: thresholding its outputs recognizes only 10 of 101 High sites. The
forest recognizes 61 of 101; six High sites are wrongly labeled Low. The two
models disagree on category for 205/450 sites, which prediction output exposes.
Score error improvement does not imply good band classification.

Classifier confusion matrix (rows official, columns predicted):

| | Low | Medium | High |
|---|---:|---:|---:|
| Low | 95 | 49 | 8 |
| Medium | 33 | 136 | 28 |
| High | 6 | 34 | 61 |

The bounded experiment tried three regression penalties and four forest settings
across three folds, with no model-family or feature-subset search. Selected:
regression penalty 0.001 (within the declared 0.1-point MAE tie tolerance, stronger
penalty preferred); forest 100 trees,max depth10,min leaf5. Forest development
macro F1 was 0.647, consistent with final test 0.645. Regression development MAE
was 9.09. The sigmoid used NumPy full-batch gradient descent, learning rate0.05,
5,000 epochs. Objective decreased from .01899 to .01409; final normalized-gradient
norm .000668 and no near-endpoint saturation. This is a fixed-budget fit, not
proof of full convergence; no optimization changes were made using test results.

## Use and reproduce

From the project root:

```bash
uv sync --locked
uv run --locked python -B -m unittest discover -s tests -v
uv run --locked python training/predict.py 159818
uv run --locked python training/predict.py 312749
```

The second example is unranked and was never used in supervised training. Unknown
IDs return a clear error and exit2. Output separates official observations from
predicted score, classifier category, score-derived category, disagreement and
uncalibrated class probabilities. Missing features and evaluation role are shown.
The CLI currently predicts known snapshot sites; arbitrary new-site input and
GUI/API integration are follow-up work.

Rebuild into a fresh dataset version/output directory (the existing version and
results refuse overwrite):

```bash
uv run --locked python training/build_ml_dataset.py --version rebuild_check --output-dir artifacts/rebuild_check
uv run --locked python training/train_ml.py --version rebuild_check --output-dir artifacts/rebuild_check
```

That reproduces the fixed protocol; it is not a new independent test set. Any
post-result feature/tuning experiment requires fresh evaluation data or explicit
exploratory labeling. Do not repeatedly tune on this test partition.

Artifacts in [artifacts/latest_v1](../artifacts/latest_v1/): dictionary, QA, full
fold/test metrics, actual/predicted test rows, loss/score/confusion plots and
`bundle.pkl`. The bundle contains both fitted preprocessing/model pipelines and
a feature/version contract; saved/reloaded predictions match. A SHA256 in results
checks accidental artifact changes. Load only locally trusted pickle artifacts;
checksums do not make untrusted pickle safe.

SQLite ML builds are transactional and refuse existing versions. On a failed
build roll back the new version; preserve original raw/harmonized data. Runtime
and model artifacts remain local. No dependencies were added beyond the existing
uv environment, and no deployment, publication or external writes occurred.

Predicting a held-out site's current official decision is not future-year
validation or independent environmental-risk assessment. Inspection availability
and score-update histories are unknown; work stage and observation intensity
may influence predictions. Useful next work is API/GUI integration and clearer
feature semantics, followed by a separately evaluated feature improvement.
