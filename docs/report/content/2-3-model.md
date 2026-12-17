### Classifier

The model is a gradient-boosted tree classifier, scikit-learn's
`HistGradientBoostingClassifier`, that predicts Low, Medium or High from the
22 features.

| Setting | Value |
| --- | --- |
| Boosting iterations | 150 |
| Maximum leaves per tree | 15 |
| Learning rate | 0.05 |
| L2 regularization | 1.0 |
| Numeric features | Missing values are filled with that feature's median (median imputation), with an added yes/no column marking them |
| Categorical features | One-hot encoding |

: {tbl-colwidths="[30,70]"}

The medians used to fill missing values and the category encodings are
computed from the training rows of each split only, so nothing from the rows
being scored leaks into training.

#### How choices were made

Every choice about features, method and settings was made on the training set
alone. The usual way to compare candidates is a fixed
validation set, but our data set is small. A validation set of 600 sites is
accurate to only about two points, which is larger than most of the
differences we needed to measure, and it would leave only 1,200 sites to
train on.

We used cross-validation instead. The training set is divided into three
folds with the same mix of categories. Each fold takes a turn as the
validation set while the model is trained on the other two. We repeated this
ten times with different divisions, so every candidate was scored on the same
30 splits and candidates were compared split by split. Averaging over 30
splits gives a steadier figure than any single validation set. We treated
differences under about half a point as too small to tell apart from noise.

The test set was not read during this work. Once the model was chosen, it was
trained on all 1,800 training sites and scored on the test set one time. The evaluation script writes its result next to the
model and refuses to run again for the same model.
