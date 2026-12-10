# Results

One page for the numbers. Each row links to the full record.

| Model | Inputs | Method | Accuracy on the 450 held-out sites | Accuracy in development cross-validation |
| --- | ---: | --- | ---: | ---: |
| Baseline forest | 8 | Random forest | 64.89% | 65.44%, on three folds |
| 19-input classifier | 19 | Boosted trees | 72.67% | 72.04% |
| **Current model**, `artifacts/model/` | 22 | Boosted trees | Not scored | **73.26%** |

- The task is predicting Colorado's official Low, Medium or High priority for
  an open orphan site. A model that always answered Medium would score 43.78%.
- The goal was 75% accuracy. It was not reached.
- Held-out accuracy is measured on 450 sites that no model was trained on.
  Development cross-validation is measured inside the other 1,800 sites, by
  training on part of them and scoring on the rest, repeated over 30 splits.
- The current model has not been scored on the held-out sites. That check is
  kept for the final model, because every look at those sites makes them a
  weaker test. Its held-out accuracy should be expected near the
  cross-validation figure, as it was for the 19-input model.

## High-priority sites

Calling a High site Low is the worst mistake for a review queue.

| Model | High sites found, of 101 held-out | High sites predicted Low |
| --- | ---: | ---: |
| Baseline forest | 61 (60.4%) | 6 |
| 19-input classifier | 75 (74.3%) | 2 |

In development cross-validation the current model finds 72.7% of High sites.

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
