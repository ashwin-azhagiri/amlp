We built an end-to-end system that learns Colorado's own prioritization and
puts it in front of reviewers with the evidence behind it. It has four parts:

1. **A data foundation.** Official ECMC and federal files are loaded into one
   SQLite database, the application database, in three layers: raw,
   harmonized and model-ready. Every value can be traced back to the row it
   came from. Training and evaluation use only ECMC's data as published on
   November 8, 2026, which we call the baseline snapshot.
2. **A prediction model.** A supervised multiclass classifier predicts each
   site's official priority category (Low, Medium or High) from its wells, inspection
   history and location. The final model is a 22-feature gradient-boosted
   classifier built with scikit-learn.
3. **A read-only API.** A small Python server scores every site with the trained
   model and serves the official priority, the model's suggestion, the
   official score, the site's wells and its full inspection history.
4. **A review app.** A browser app with a review queue, site lookup, site
   details, a map, charts and an admin page. Reviewers compare the official
   and model priorities side by side, and an operator can upload new ECMC data
   to re-score every site without changing code or retraining.

**Who it is for.** *Reviewers* (program staff, analysts) use it to work
through sites that need attention: sites with no official priority, new sites,
and sites whose data changed. *Operators* keep it current by uploading
Colorado's newest GIS files.

**Design principles.** The project follows four rules throughout:

- **The target is the state's own ranking.** The model predicts the official
  priority category, so it is judged against real decisions.
- **No leakage of the answer.** The official score is not a model feature.
  Display-only fields such as operator name and well API number are also kept
  out, and the server refuses to start if one appears among the features.
- **Choices are made on the training set.** Every choice about model
  features, method and settings was made by cross-validation on the 1,800
  sites of the training set. The final model was scored once on the 450 sites
  of the test set, after it was chosen.
- **People make the decision.** The app shows a suggested category and the
  evidence. It does not tell anyone to plug a well.
