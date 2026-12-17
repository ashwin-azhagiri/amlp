# 19-input classifier (`latest_v2`): checks, training and held-out comparison

This records the comparison of the 19-input classifier with the eight-input
baseline forest.

**Outcome: `latest_v2` replaced the baseline forest.** It scored 72.67%
accuracy on the 450 held-out sites against 64.89% for the forest, with fewer
High-priority mistakes. It was later replaced by the 22-input model; see
[results](RESULTS.md).

The 450 held-out sites were already used to report the baseline forest. This is
a comparison on a reused holdout, not a fresh test. Any further model change
needs another labeled dataset for an independent result.

## Held-out comparison

Both saved models were scored once on the identical 450 sites (Low 152, Medium
197, High 101). The forest reproduced its saved predictions exactly.

| Measure | `latest_v2` (19 inputs, boosted trees) | Baseline forest (8 inputs) | Change |
| --- | ---: | ---: | ---: |
| Accuracy | **72.67%** | 64.89% | +7.78 points |
| Macro F1 | **0.732** | 0.645 | +0.087 |
| High recall | **74.26%** (75 of 101) | 60.40% (61 of 101) | +14 sites |
| High sites predicted Low | **2** | 6 | −4 |
| Low recall | 74.3% | 62.5% | |
| Medium recall | 70.6% | 69.0% | |

Rows are the official category and columns are the prediction, in the order
Low, Medium, High.

| Official | `latest_v2` | Baseline forest |
| --- | --- | --- |
| Low | 113 / 39 / 0 | 95 / 49 / 8 |
| Medium | 32 / 139 / 26 | 33 / 136 / 28 |
| High | 2 / 24 / 75 | 6 / 34 / 61 |

Site by site, both models were right on 267 sites and both wrong on 98.
`latest_v2` alone was right on 60 and the forest alone on 25. A two-sided sign
test on those 85 sites gives p = 0.0002.

### By wells remaining

| Group | Sites (Low / Medium / High) | `latest_v2` accuracy | Forest accuracy | `latest_v2` High recall | Forest High recall |
| --- | --- | ---: | ---: | ---: | ---: |
| Wells remaining | 197 (85 / 100 / 12) | 78.68% | 75.63% | 83.3% (10 of 12) | 75.0% (9 of 12) |
| No wells remaining | 253 (67 / 97 / 89) | 67.98% | 56.52% | 73.0% (65 of 89) | 58.4% (52 of 89) |

Most of the gain is on sites with no wells remaining. Those sites hold 89 of
the 101 High labels and remain the harder group. Neither model predicted Low
for a High site that still has wells.

## Decision rule

The rule was written to `artifacts/archive/latest_v2/training.json` before any held-out
label was read. All five conditions held.

| Condition | Result |
| --- | --- |
| Feature checks passed | Yes, 20 of 20 |
| Development result reproduced | Yes, to the last digit |
| Held-out accuracy above the baseline | Yes |
| Held-out macro F1 above the baseline | Yes |
| No material deterioration in High-priority errors | Yes, they improved |

Material deterioration was defined as more than two fewer High sites correct,
or more than two additional High sites predicted Low.

## Feature checks

`training/verify_features_v2.py` checks the inputs before training and reads
development categories only. Full output is in
[feature_qa.json](../artifacts/archive/latest_v2/feature_qa.json).

- **Join.** One row for each of the 2,263 open sites. 1,800 development, 450
  held-out, 13 unranked.
- **Labels and splits.** Development class and fold counts match the baseline
  QA. The 450 held-out Location IDs match the baseline prediction file. No group
  appears in both partitions.
- **Values.** The 11 derived inputs stored in the database reproduce with the
  original code and with a separate SQL aggregation. Zero mismatches.
- **Leakage.** No score, category, identifier or operator field is an input.
  The strongest single input reaches 53.9% development accuracy on its own
  against a 43.7% majority baseline, so no input reveals the label.
- **Cutoff.** No well date or inspection record after November 8, 2026 is used.
  The latest status date in use is October 23, 2026.
- **Ambiguous links.** No well is linked to more than one site and no
  inspection document is linked to more than one site, so nothing is excluded.
- **Missing values.** Rates are similar in development and held-out sites.
  Vertical depth is missing for 1,657 sites. 70 sites have only site-level
  inputs.

The ordered input list, definitions and a checksum of the values are in
[feature_contract.json](../artifacts/archive/latest_v2/feature_contract.json).

## Training

`training/train_classifier_v2.py` uses the 1,800 development sites only.

| Inputs and model | Development accuracy | Macro F1 | High recall | High predicted Low |
| --- | ---: | ---: | ---: | ---: |
| 19 inputs, boosted trees (`latest_v2`) | 71.67% | 0.719 | 70.8% | 7 |
| 19 inputs, forest | 70.78% | 0.710 | 68.6% | 10 |
| 8 inputs, forest | 65.44% | 0.647 | 56.6% | 27 |

These are means over the three stored folds, and they equal the November
exploratory run exactly. High predicted Low is the total across the folds.

The recipe is scikit-learn's `HistGradientBoostingClassifier` with 150
iterations, 15 leaf nodes, learning rate 0.05, L2 regularization 1.0, no early
stopping and seed 42. Numeric inputs get median imputation with missing
indicators. Categories are one-hot encoded. Preprocessing is fitted on training
rows only. There was no tuning. The final model was refitted on all 1,800
development sites. It reloads and refits to identical predictions.

The saved model fits its own training sites at 91.3% accuracy. The gap to 72%
on unseen sites shows it memorizes part of the training data. The held-out
figure is the one to quote.

## Limits

- **Reused holdout.** See the note at the top.
- **Current-state inputs.** Well-status shares, status age, remaining wells and
  the program's total-well count describe how far cleanup has progressed. They
  suit sites already in the inventory. A site that has just entered it may not
  have them.
- **Program well count.** `source_total_wells` is the program's published count.
  It is zero at 589 sites and below the linked GIS well count at 549.
- **Geography.** Basin can capture regional practice. The result does not show
  the model transfers to other regions.
- **Decision replication.** The model predicts the official category. It does
  not measure physical risk independently.
- **Probabilities.** They are uncalibrated and should not be shown as
  confidence.

## Files

| File | Contents |
| --- | --- |
| `artifacts/archive/latest_v2/model.pkl` | Saved classifier with its preprocessing and input list |
| `artifacts/archive/latest_v2/training.json` | Recipe, fold metrics, reproduction check, decision rule, model checksum |
| `artifacts/archive/latest_v2/holdout_comparison.json` | Full held-out metrics for both models |
| `artifacts/archive/latest_v2/holdout_predictions.csv` | Per-site held-out predictions for both models |
| `artifacts/archive/latest_v2/feature_contract.json` | Ordered inputs, definitions, lineage |
| `artifacts/archive/latest_v2/feature_qa.json` | Feature check results |

## Rerun the checks

```bash
uv run --locked python -B training/verify_features_v2.py
uv run --locked python -B -m unittest tests.test_classifier_v2 -v
```

The verification also creates the 11 derived inputs in a freshly built
database that lacks them. The training and held-out scripts refuse to overwrite
their saved outputs. The held-out comparison is not repeated.
