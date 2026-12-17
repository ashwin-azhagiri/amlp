The report uses plain names for the parts of the project. This table gives
the matching files and folders in the source code repository.

| Name in this report | In the repository |
| --- | --- |
| Application database | `data/amlp.sqlite`, built locally by the database build pipeline and not stored in Git |
| Database build pipeline | `data_build/build_research_db.py`, then `training/build_ml_dataset.py` for the model-ready tables |
| Training and evaluation | `training/` |
| Trained model | `artifacts/model/model.pkl` |
| Test set results | `artifacts/model/holdout_evaluation.json` |
| Server | `app/server/serve_api.py` |
| Review app | `app/ui/` |
| API contract | `API.md` and `docs/openapi.json` |

: {tbl-colwidths="[32,68]"}
