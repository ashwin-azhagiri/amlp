# Feature audit and improvement exploration

2026-11-08. User requested a source/join audit, additional features, older-data vs
XGBoost guidance, and a target of at least 75%. Interpret that target as category
accuracy while continuing to report macro F1 and High recall.

## What the MVP used

| Feature | Grain/meaning |
|---|---|
| Remaining wells | Current OWP site count, invalid count combinations NULL |
| Linked well count | Distinct unambiguous current-GIS well APIs |
| Oldest well age | Maximum spud-derived age at the retrieval cutoff |
| Median measured depth | Positive measured depths across distinct well APIs |
| Median vertical depth | Positive vertical depths; paired vertical>measured invalid |
| Predominant well class | Mode of source categories, ties Mixed |
| Inspection recency | Days since last eligible directly attributed inspection |
| Recent inspection count | Distinct inspection documents in prior three years |

These are a deliberately thin baseline. The first model did not include detailed
condition findings, well-status composition, elevation, ownership or population/
water proximity. It should not be described as already using all available risk
factors. The [Colorado scoring description, PDF p10](https://oklahoma.gov/content/dam/ok/en/iogcc/documents/publications/prioritization_report_7.10.23.pdf#page=10)
includes engineering conditions, environmental/reclamation conditions and
population/context alongside years in service.

## Independent raw → harmonized → ML check

A separate read-only audit rebuilt values without calling the ML builder:

- 2,250 numeric scores/categories: **zero mismatches**, including source snapshot
  and raw-row references. 3,045 raw Location IDs → 2,263 eligible open → 2,250 ranked.
- All eight features across all 2,250 sites: **zero mismatches**.
- Physical summaries use 2,360 distinct current-GIS APIs and site Location IDs;
  joins aggregate/deduplicate before becoming one site row. API, facility and
  non-location asset IDs are not treated as interchangeable Location IDs.
- Inspection features use 12,940 unique eligible documents across 1,965 sites.
  One incoherent-date document contributes nothing. Child site disagreements
  are excluded from the subsequent feature exploration.
- No shared current APIs across supervised sites; no cross-partition group overlap.
- Source site384593 has total wells0, remaining1. The inconsistent remaining count
  becomes NULL and is flagged; its label is retained.
- Depth units follow the earlier official-schema audit; the retained current ZIP
  lacks its own unit metadata annotation. Do not overstate this evidence.

No existing join bug was found. Sparse coverage is real: historical API links
recover positive depth for only 2 of the 205 currently missing-depth sites,
subject to attribution checks. This cannot yield hundreds of recovered examples.

## Actual split used

Fixed seed42 and stratified classes:

| Partition | Sites | Low | Medium | High |
|---|---:|---:|---:|---:|
| Development | 1,800 | 606 | 786 | 408 |
| Original final test | 450 | 152 | 197 | 101 |
| Each validation fold inside development | 600 | 202 | 262 | 136 |

Each candidate trains on1,200 and validates on600, rotating through three folds.
The selected models were then fit on all1,800 before the original one-time test.
Preprocessing learns only from each training subset. Split membership is stored
in `ml_splits`; same source features/splits serve both target types.

The original test has now been viewed and discussed. New improvement experiments
below load **only development labels**, reuse those development folds, and do not
compute any new test metrics. Their results are exploratory model selection,
not independent confirmation that 75% has been reached.

## Derived features and bounded comparison

Implemented [explore_ml_improvements.py](../../training/research/explore_ml_improvements.py).
Candidate features/row provenance are stored separately in SQLite
`ml_feature_candidates` under `research_v1`; `latest_v1` features, models and
original evaluation artifacts remain unchanged.

Additional numeric predictors: total source wells, maximum measured depth,
median well age, median ground elevation, fractions of APIs with source status
PA/SI/PR, median days since status update, recent action-bearing document count,
and all-history spill-document count. Additional categorical predictor: basin.
This makes19 inputs including the original8. Source status codes remain named
codes, not invented severity levels. Source status dates measure update age,
not a guaranteed date of abandonment/plugging. Action/spill counts are recorded
history, not proof of active unresolved problems. There is no NLP or new download.

Six predetermined development comparisons: baseline versus derived versus
otherwise identical derived-without-basin; each tested with the original forest
and one fixed scikit-learn histogram gradient-boosted classifier. The latter is
**not XGBoost** and required no dependency changes. Both fit preprocessing inside
folds. No exhaustive tuning or final-test reruns were performed.

| Inputs/model | Mean development accuracy | Macro F1 | High recall |
|---|---:|---:|---:|
| Original8 / forest | 65.44% | .647 | 56.6% |
| Original8 / boosted trees | 64.00% | .636 | 59.8% |
| Derived19 / forest | 70.78% | .710 | 68.6% |
| Derived19 / boosted trees | **71.67%** | **.719** | **70.8%** |
| Derived without basin / forest | 70.78% | .709 | 67.6% |
| Derived without basin / boosted trees | 70.22% | .705 | 69.9% |

The improvement appears primarily associated with additional features; boosting
alone did not improve the baseline. These few comparisons do not identify which
individual added feature causes the gain. Basin helps the boosted comparator
modestly, but regional practice/proximity can inflate same-region performance.
Results do not demonstrate generalization to unseen regions. **75% remains unmet.**
Full fold metrics: [development_results.json](../../artifacts/improvement_research/development_results.json).

## Additional feature leads, measured on ranked sites

- **Status/elevation:** unambiguous wells at2,150sites; ground elevation2,056.
  These motivated the derived comparison above.
- **Ownership:** surface ownership broadly present (Fee1,992,State210,Federal44,
  Indian4,Tribal2; two conflicts). Conflicting values need NULL handling. Ownership
  and federal *program status* are distinct; do not change the cohort via ownership.
- **Corrective actions:** records at1,363sites all-history, only88 recently.
  Equipment-specific coded presence/action recency could improve the crude counts.
- **Reclamation:**1934sites have rows, but many populated fields are old. Latest
  nonblank InterimOverall874sites but only14recent; FinalOverall327/31recent;
  NoxWeeds771/5recent. P/I/F codes vary by field/era. Excluded from the experiment
  rather than silently carrying old/deprecated conditions forward as current.
  Future use needs a code legend, observation-age feature and same-date conflict rule.
- **MIT:**986 eligible tests across367sites using current APIs; pressure/loss/gain
  are potential inputs with dates/units and missingness. Operational test status
  is not pass/fail. A submitted/approved form is not proof of integrity.
- **Spills:**amount categories343sites all-history,20recent. Bounds are not exact
  volumes. Count history is already explored; magnitude needs further semantics.
- **Exposure:** population density, water/sensitive-receptor proximity and
  disproportionately impacted communities are closer to documented scoring
  factors. They require new geographic sources and valid site-coordinate joins.

Non-location OWP Pit/Spill/Pipeline IDs lack direct harmonized Location IDs.
Never join their numeric asset identifiers to site Location IDs by equality.

## XGBoost versus older years: recommendation

Try a **small XGBoost classification comparison on the same development folds**
after the candidate feature checks. It is a practical next comparator, not a
promise of an extra3.3percentage points. No XGBoost dependency has been added in
this pass; existing sklearn boosting provided the initial controlled comparison.
Use CPU, fixed seed and a small predeclared depth/learning-rate/round grid, track
accuracy plus macroF1/High recall and fit time. Keep the original MVP intact.
Official references: [XGBoost parameters](https://xgboost.readthedocs.io/en/stable/parameter.html),
[scikit-learn boosted trees](https://scikit-learn.org/stable/modules/ensemble.html#histogram-based-gradient-boosting).

Older data is a second step. The November2025 archive contains2,273 scored
Location IDs (distinct from2,299 typed-asset score/category pairs);1,943 overlap
current training sites. Those are repeated site observations, not2,273 new
independent examples. The annual PDFs and2019GIS contain categories without
numeric scores. Earlier population eligibility must be recomputed for each date.

Reconstruct features at the corresponding snapshot: age recalculated to that
cutoff, dated inspections/tests with availability checks, and historical status/
well membership rather than today's status assigned backwards. Current source
fields can be backfilled; event dates alone are not exact historical versions.
Group repeated sites/APIs together or use a declared forward-time evaluation,
separating prediction for previously seen sites from new-site generalization.
Do not simply concatenate old labels onto current features.

Keep75% as an objective rather than a stopping rule that encourages test-set
chasing. First validate additional features and bound a boosting comparison;
then obtain genuinely new/fresh evaluation data before asserting the target is
met independently. Future results on the original450sites must be labeled reuse.
