# Results

One page for the numbers. Each row links to the full record.

| Model | Inputs | Method | Accuracy on the 450 held-out sites | Accuracy in development cross-validation |
| --- | ---: | --- | ---: | ---: |
| Baseline forest | 8 | Random forest | 64.89% | 65.44%, on three folds |
| 19-input classifier | 19 | Boosted trees | 72.67% | 72.04% |
| **Current model**, `artifacts/model/` | 22 | Boosted trees | **75.33%** | 73.26% |

- The task is predicting Colorado's official Low, Medium or High priority for
  an open orphan site. A model that always answered Medium would score 43.78%.
- The goal was 75% accuracy. The current model reaches 75.33% on the held-out
  sites. Its cross-validation figure is 73.26%, and one 450-site check is
  accurate to about two points either way, so the goal is met narrowly.
- Held-out accuracy is measured on 450 sites that no model was trained on.
  Development cross-validation is measured inside the other 1,800 sites, by
  training on part of them and scoring on the rest, repeated over 30 splits.
- The current model was scored on the held-out sites once, after it was
  chosen. Those sites had already been used to report the two earlier models,
  so this is a reused test. No choice about the current model was made from it.

## December's new sites

The December 9 GIS pair adds 207 open sites. Only 9 already carry an official
category: 2 High and 7 Low, 7 of them from one family of Las Animas wells. The
current model agrees on all 9. That is too few, and too alike, to report as
accuracy. They were never used for training, tuning or selection. List:
`artifacts/model/december_new_sites.json`.

## High-priority sites

Calling a High site Low is the worst mistake for a review queue.

| Model | High sites found, of 101 held-out | High sites predicted Low |
| --- | ---: | ---: |
| Baseline forest | 61 (60.4%) | 6 |
| 19-input classifier | 75 (74.3%) | 2 |
| **Current model** | **80 (79.2%)** | **1** |

Current model by site type: 77.66% on the 197 sites with wells remaining and
73.52% on the 253 without. Full figures:
`artifacts/model/holdout_evaluation.json`.

## What moved the number

| Change | Effect |
| --- | --- |
| 8 inputs to 19 (well status, elevation, depth, basin, program well count) | +7.8 points held-out |
| Adding distance to the nearest town and surface ownership | +1.2 points in cross-validation |
| Changing the method: score regression, forest, neural networks, SVM, logistic regression | None better. The course's main methods trailed by 3.5 to 8.4 points |
| Inspection findings, community context, town population, county population | Inside the noise |

More information helped. A different method did not. Colorado publishes the
factors it scores and not their weights, and the model has data for only a
few of those factors.

## Limits

- The model predicts the state's category. It does not measure physical risk.
- All results come from one snapshot, November 8, 2026. They do not show how
  the model performs in a later year.
- The held-out sites have been used for two models, so they are a reused test.
- Class probabilities are uncalibrated and are not confidence levels.

## Full records

- [Baseline models](BASELINE_RESULTS.md)
- [19-input classifier and the held-out comparison](CLASSIFIER_V2_RESULTS.md)
- [Improvement rounds 1 to 3 and the scoring-factor research](research/MODEL_IMPROVEMENT.md)
- [The 22 model inputs](MODEL_INPUTS.md)
