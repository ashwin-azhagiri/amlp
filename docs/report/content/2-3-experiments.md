### Experiments

We started from the baseline model, the eight-feature random forest we
presented at the midterm on this same baseline snapshot, and changed one
thing at a time: first the features
and method together, then features alone, then the method alone.

#### Baseline model to 19 features

The baseline model used well counts, well age,
depth, well class and two inspection measures. It reached 64.9% on the
test set. Adding eleven features (well status shares, ground elevation,
maximum depth, basin, total wells, corrective actions and spills) and
switching to boosted trees raised that to 72.7%.

#### More model features

An analysis of the 19-feature model's errors on the training set showed that
ground elevation was acting as a stand-in for location, and the model had no
direct measure of where a site is or how many people live nearby. We built
six groups of candidate features and added each to the 19.

| Added to the 19 features | Cross-validation accuracy | Change (points) |
| --- | ---: | ---: |
| Nothing | 72.04% | |
| Distance to the nearest town and nearest city | 73.02% | +0.98 |
| Surface ownership | 72.53% | +0.49 |
| Town population within 5 km and 20 km | 72.38% | +0.33 |
| County population | 72.33% | +0.29 |
| Whether inspection forms had an equipment section | 72.02% | -0.03 |
| Days since the last corrective action | 71.73% | -0.31 |
| **Town distance and surface ownership (22 features)** | **73.26%** | **+1.22** |

: {tbl-colwidths="[50,30,20]"}

Town distance and surface ownership carried nearly all of the gain, so the
final model uses those two and stays at 22 features. A later comparison added counts
of inspections with violations and Colorado's disproportionately impacted
community data, chosen to match factors the state says it scores. Neither
changed accuracy by more than 0.2 points.

One feature was removed even though it helped. The number of years a site has
been on the official list raised accuracy by about one point. It worked
because newly listed sites are almost always ranked Low, which describes the
program's history and not the site. Twelve of the 13 unranked sites are new,
so a model given this feature pushed them toward Low, the opposite of what a
review queue is for. We adopted the rule that a feature must describe the site
or its surroundings.

#### Other methods

We then held the 22 features fixed and compared methods on the same splits.

| Method | Cross-validation accuracy | Change (points) |
| --- | ---: | ---: |
| **Boosted trees (final model)** | **73.26%** | |
| Boosted trees, stronger regularization | 73.52% | +0.26 |
| Boosted trees predicting the score, then cut into categories | 72.64% | -0.62 |
| Random forest | 72.36% | -0.91 |
| Neural network, two hidden layers | 69.76% | -3.50 |
| Support vector machine | 69.49% | -3.77 |
| Logistic regression | 64.89% | -8.37 |

: {tbl-colwidths="[50,30,20]"}

No method beat the boosted trees by more than the noise in the comparison. The more regularized
setting gained 0.26 points and won on only 14 of the 30 splits, so we kept
the original settings. The model that predicted the score did so well but pulled its
predictions toward the middle, and found 66% of High sites against 73% for
the classifier. Across these comparisons, adding information about the site helped
and changing the method did not.
