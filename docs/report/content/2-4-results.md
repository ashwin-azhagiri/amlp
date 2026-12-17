## Results and Evaluation

### Test set

@tbl-results compares the three models on the 450 sites of the test set. A model
that always answered Medium would score 43.8%.

| Model | Features | Accuracy | High sites found (of 101) | High predicted Low |
| :--- | ---: | ---: | ---: | ---: |
| Baseline model (random forest) | 8 | 64.9% | 61 | 6 |
| Boosted trees | 19 | 72.7% | 75 | 2 |
| **Final model** | **22** | **75.3%** | **80** | **1** |

: Results on the test set of 450 sites. {#tbl-results tbl-colwidths="[32,11,12,25,20]"}

For a review queue, the costly mistake is calling a High site Low, because
that site drops to the bottom of the list. The final model does this once in
101 High sites, against six for the baseline model. @tbl-confusion shows where its
errors fall: almost all are between neighboring categories, and Medium sites
are the hardest, at 70.6%.

| Official priority | Predicted Low | Predicted Medium | Predicted High | Recall |
| :--- | ---: | ---: | ---: | ---: |
| Low (152) | 120 | 32 | 0 | 78.9% |
| Medium (197) | 32 | 139 | 26 | 70.6% |
| High (101) | 1 | 20 | 80 | 79.2% |

: Final model on the test set, by official priority category. {#tbl-confusion tbl-colwidths="[22,18,24,19,17]"}

Accuracy is 77.7% on the 197 test sites that still have wells and 73.5%
on the 253 that do not.

### Sites added in December

A newer pair of ECMC files, dated December 9, 2026, added 207 open sites. We
kept them out of training and model selection. Only nine of them already
have an official priority category, two High and seven Low, and the final model
agrees with all nine. That is too few sites, and seven of them are too alike,
to report as an accuracy figure. The other 198 are unranked, and the
application places them in the review queue with the model's suggested
category.

### Limitations

- The model predicts the state's priority category. It supports review and
  is not a measure of physical risk.
- The model works from public records alone. Colorado scores about fourteen
  factors, and several, such as leaking wells, pressure tests and equipment
  condition, come from field assessments that are not published.
- The same test set was used to report all three models. Cross-validation on
  the training set gave 73.3%, within about two points of the test result.
  The state's next priority list would give a fresh test.
- Uploads cover the GIS files. Inspection records are carried forward from
  the baseline snapshot.
- The class probabilities are not calibrated and should not be read as
  confidence levels.
