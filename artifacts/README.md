# Saved models and results

| Folder | Contents |
| --- | --- |
| `model/` | **The current model.** Load this one. `model.pkl` is the classifier with its input list, and `training.json` records its version, inputs and cross-validation results. |
| `archive/` | Earlier models, kept so their reported results can be reproduced. `archive/latest_v2/` is the 19-input classifier and its held-out comparison. |
| `latest_v1/` | The eight-input baseline forest and its evaluation. `training/predict.py` loads it. |
| `feature_research_v2/`, `method_research_v1/`, `feature_research_v3/` | Cross-validation results for improvement rounds 1 to 3. |
| `improvement_research/`, `population_v1/` | November exploration results. |

`model/` always holds the model to serve. When a better model is adopted, the
old contents move to `archive/` under their version name and the new files
take their place, so nothing that loads `artifacts/model` needs to change.
`training/inference.py` loads `artifacts/model` by default and reports the
version it finds in `model_version`.

The current model is version `latest_v3`: 22 inputs, 73.26% accuracy in
development cross-validation. See
[model improvement research](../docs/research/MODEL_IMPROVEMENT.md).
