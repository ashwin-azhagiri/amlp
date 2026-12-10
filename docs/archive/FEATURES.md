# Feature and modeling decision register

Frozen 2026-11-08 for the current submission snapshot. Distinguish trained
features, research candidates and ideas that were never tested. No feature was
shown individually to be useless by the experiments so far.

## Trained submission models: latest_v1

Both saved models use these eight inputs, with training-only imputation,
missing-value indicators and categorical encoding:

| Column | Definition |
|---|---|
| remaining_wells | Valid current site remaining-well count |
| linked_well_count | Distinct unambiguously linked current GIS APIs |
| oldest_well_age | Maximum valid spud-derived age at snapshot |
| median_measured_depth | Median valid measured well depth |
| median_vertical_depth | Median valid vertical depth |
| predominant_well_class | Mode of source well classes; ties Mixed |
| inspection_recency_days | Days since latest eligible direct-site inspection |
| recent_inspection_count | Distinct eligible inspection documents in prior3years |

Official score/category, Location ID/API/operator/name and raw program work status
are excluded from predictors. Scores/categories are targets only. Zero remaining
wells remains a valid input; those sites can still need cleanup. Missing history
is not a finding that the site is safe. Independent raw-to-ML recomputation
found zero mismatches for all eight features and2,250 targets.

## Actually tried: development-only candidates

`ml_feature_candidates`, research_v1, adds11 inputs to the original8:

- source_total_wells; max_measured_depth; median_well_age; median_ground_elevation.
- fraction_status_PA; fraction_status_SI; fraction_status_PR; median_status_age_days.
- corrective_action_documents_3y; spill_documents_all_history; basin.

The fixed six-comparison experiment used original8/derived19/derived18 without
basin, each with a forest and a sklearn histogram boosted classifier. Results:

| Input/model | Mean development accuracy | Decision |
|---|---:|---|
| Original8 / forest |65.44%| Submission model family retained |
| Original8 / boosted |64.00%| Not promoted; no gain in this comparison |
| Derived19 / forest |70.78%| Retain as promising candidate |
| Derived19 / boosted |71.67%| Best research result; not a held-out test score |
| Derived18 without basin / forest |70.78%| Sensitivity check; basin adds little here |
| Derived18 without basin / boosted |70.22%| Basin adds modest value here |

These comparisons do not isolate individual feature contributions. Do not claim
we discarded particular columns on the basis of an individual ablation. No new
model artifact was promoted to the prediction CLI from this research.

## Candidate ideas from Janvi's model

Janvi's July 2025 pipeline uses 57 feature columns out of 64 total table columns.
The features are four inspection history summaries, 20 child-document and
corrective-action counts, ten comment keyword counts, 15 well summaries and
counts, five geography fields, and three mechanical integrity test summaries.
Her model excludes 265 sites without pre-cutoff inspection records from training
and evaluation. [Feature builder](../../archives/prototypes/orphan_well_map_project/code/build_site_dataset.py)
· [Results](../../archives/prototypes/orphan_well_map_project/RESULTS.md)

- **Try first:** distance to the nearest city. It led her permutation importance
  ranking, and it can be recomputed for our snapshot. Compare it with the
  population context features and check whether the lift survives operator-grouped
  validation.
- **Try as a small block:** tank/berm and idle-well inspection document counts,
  and count of plugged and abandoned wells. Use the same dated source and
  attribution rules as the current model. Compare against our existing inspection
  recency, corrective-action and spill counts and well-status fractions.
- **Review before adoption:** keyword counts mix positive findings with negations
  such as `no leak`. Document counts can reflect inspection activity. Review the
  dates behind dashboard-derived coordinates and well attributes, and distinguish
  missing inspection history from a known zero count.

Evaluate additions on the same current cohort, model family, and development
folds as the 19-feature candidate. Janvi's 1,632 labeled training sites overlap
1,619 of our labeled sites, including 329 test sites. Official categories differ
on 336 shared sites across the two snapshots. Her fitted browser model cannot
serve as an independent comparison on our existing holdout.

## Implemented, not trained

`county_population_2025` in ml_population_features population_v1 covers all2,263
candidate sites including2,250ranked. Source: Census Vintage2025, estimateJuly2025,
releasedMarch2026. Geographic county/FIPS assignment is used; two disagreements
with well API county codes are flagged for review. The county total is broad
context, not nearby residents. It has not yet been included in model fitting.
County density is NULL because the retained county boundaries lack official
land-area values. Do not invent a land-area denominator from longitude/latitude.

## Approved additional features: exponential town population

User selected **exponential distance decay**, planned after the frozen submission:

`town_population_potential_h5km = sum(P_j * 2**(-distance_km_j / 5))`

`town_population_potential_h20km = sum(P_j * 2**(-distance_km_j / 20))`

P_j is the population of a consistently defined Census place, with explicit
vintage and representative point. The5/20km parameters are **half-weight distances**,
not e-folding lengths. At distance h the contribution is half the population;
at2h it is one quarter. These are weighted-person indices, not literal exposure
counts or people/km. Use two aggregate columns rather than273 separate town columns.

No town inventory, distance matrix or resulting features have been built.
Include unincorporated Census places and nearby out-of-state places where needed;
avoid counting metro totals together with their component towns. Town centers
approximate where people live; later Census-block weighting improves this.
Freeze the two scales first; compare on development data without test-score chasing.

## Excluded or set aside, with reasons

| Feature/approach | Actual status and reason |
|---|---|
| Production quantities | Audited, not trained: sparse matched orphan-site coverage; revisions/acceptance dates and grain need care |
| MIT/pressure/loss-gain | Audited, not trained: useful measurements at367sites, sparse; units/status and availability require validation |
| Spill magnitude | Audited, not trained: bounds/categories, not exact volumes; limited recent coverage |
| Detailed reclamation P/I/F fields | Explored, excluded before fitting: many populated observations are old/deprecated; code legends/observation ages needed |
| Universal adverse-status flag | Rejected interpretation: codes refer to different raw fields/eras; no single shared severity meaning |
| Action presence as unresolved failure | Rejected interpretation: recorded action does not show whether subsequently resolved |
| Historical API recovery | Audited, not adopted: positive depth recoverable for only2of205missing-depth sites, subject to attribution rules |
| Non-location OWP asset ID equality joins | Rejected: pit/pipeline/spill numeric IDs are not site Location IDs |
| Per-town273-column representation | Discussed, not trained: computationally feasible but unnecessary geographic fingerprinting/overfitting risk |
| Simple population/distance | Discussed, superseded by exponential: singular at zero and long-distance dominance concerns |
| Inverse-square/Gaussian weighting | Discussed standard alternatives, not trained; exponential selected for the next features |
| Arbitrary polynomial distance weighting | Not adopted: need monotone nonnegative decay; unconstrained polynomials can violate it |
| County-center distance | Not adopted: county centers do not locate population accurately |
|101unordered score classes | Not trained: numeric score has meaningful ordering/distance; bounded regression chosen |
| Current priority score as category input | Excluded as target leakage |
| Multi-year concatenation with current attributes | Deferred: must reconstruct dated membership/status/availability; repeated sites need grouped or temporal evaluation |

## Other retained ideas

- fraction_wells_remaining, valid denominator only; age/depth ranges within site.
- Action recency and action-bearing/all-inspection document fraction in one window.
- Latest stormwater/equipment/reclamation code plus observation age, after semantics checks.
- County or tract population density with official area; local population within5km.
- Census-block exponential population potential; distance to urban boundaries.
- Surface/mineral ownership; distance to surface water and other sensitive receptors.
- Better integrity indicators: dated bradenhead/MIT measurements with verified units.
- A bounded XGBoost comparison. XGBoost was **not installed or tested**; sklearn
  boosting was tested. No claim of XGBoost performance is supported yet.
- Historical numerical scores/annual labels with features available at those dates.

Original model choices considered but **not fitted**: logistic classifier, ridge
score regression and forest score regression. They were superseded in planning,
not empirically defeated. SciPy L-BFGS-B was replaced before implementation by
Homework1-style NumPy gradient descent. Deeper networks/AutoML remain unnecessary
for the current scope. See [population plan](POPULATION_FEATURE_PLAN.md),
[feature audit](FEATURE_AUDIT_AND_NEXT_EXPERIMENTS.md) and
[original results](../BASELINE_RESULTS.md) for evidence and limitations.
