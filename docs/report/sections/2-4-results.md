## Results and Evaluation

### Held-out sites

@tbl-results compares the three models on the 450 held-out sites. A model
that always answered Medium would score 43.8%.

| Model | Inputs | Accuracy | Macro F1 | High sites found (of 101) | High predicted Low |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline random forest | 8 | 64.9% | 0.645 | 61 | 6 |
| Boosted trees | 19 | 72.7% | 0.732 | 75 | 2 |
| **Final model** | **22** | **75.3%** | **0.759** | **80** | **1** |

: Results on the 450 held-out sites. {#tbl-results tbl-colwidths="[26,10,13,13,20,18]"}

For a review queue, the costly mistake is calling a High site Low, because
that site drops to the bottom of the list. The final model does this once in
101 High sites, against six for the baseline. @tbl-confusion shows where its
errors fall: almost all are between neighboring categories.

| Official category | Predicted Low | Predicted Medium | Predicted High | Found |
| --- | ---: | ---: | ---: | ---: |
| Low (152) | 120 | 32 | 0 | 78.9% |
| Medium (197) | 32 | 139 | 26 | 70.6% |
| High (101) | 1 | 20 | 80 | 79.2% |

: Final model on the held-out sites, by official category. {#tbl-confusion tbl-colwidths="[24,19,21,19,17]"}

Accuracy is 77.7% on the 197 held-out sites that still have wells and 73.5%
on the 253 that do not.

### Sites added in December

A newer pair of ECMC files, dated December 9, 2026, added 207 open sites. We
kept them out of training and model selection. Only nine of them already
carry an official category, two High and seven Low, and the final model
agrees with all nine. That is too few sites, and seven of them are too alike,
to report as an accuracy figure. The other 198 are unranked, and the
application places them in the review queue with the model's suggested
category.

### Limitations

- The model predicts the state's category. It does not measure physical risk,
  and it inherits whatever the state's ranking favors or overlooks.
- Colorado scores about fourteen factors, and public data covers only a few
  of them. Factors such as leaking wells, pressure tests and equipment
  condition come from field assessments, which is the most likely reason
  accuracy levels off in the mid-70s.
- All results come from one snapshot. They do not show how the model performs
  after the state re-ranks its list.
- The held-out sites were also used to report the two earlier models, so
  75.3% is a reused test. Cross-validation on the development sites gave
  73.3%, and a 450-site check is accurate to about two points either way.
- The class probabilities are not calibrated and should not be read as
  confidence levels.
