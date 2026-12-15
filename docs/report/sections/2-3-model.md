### Classifier

The model is a gradient-boosted tree classifier, scikit-learn's
`HistGradientBoostingClassifier`, that predicts Low, Medium or High from the
22 inputs.

| Setting | Value |
| --- | --- |
| Boosting iterations | 150 |
| Maximum leaves per tree | 15 |
| Learning rate | 0.05 |
| L2 regularization | 1.0 |
| Numeric inputs | Median imputation, with an added indicator for each input that had missing values |
| Categorical inputs | One-hot encoding |

: {tbl-colwidths="[30,70]"}

The imputation medians and the category encodings are fit on the training
rows of each split only, so nothing from the rows being scored leaks into
training.

#### How choices were made

Every choice about inputs, method and settings was made on the 1,800
development sites. With that few sites, one validation split is noisy: a
600-site check is accurate to only about two points. Each candidate was
therefore scored on the same 30 splits, ten repeats of stratified three-fold
cross-validation, and candidates were compared split by split. We treated
differences under about half a point as unresolved.

The 450 held-out sites were not read during development. Once the model was
chosen, it was trained on all 1,800 development sites and scored on the
held-out sites one time. The evaluation script writes its result next to the
model and refuses to run again for the same model.
