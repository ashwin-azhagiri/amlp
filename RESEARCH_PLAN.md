# Research plan and request ledger

Updated 2026-11-08. This is the active research tracker. The user has now requested
a simple implementation plan after the completed raw/harmonized work.

## Midterm progress-video delivery — latest instruction

The current submission is only a progress video. Designated the preserved
technical snapshot as midterm progress. User requested decisions on data/cleaning,
model/loss/tuning, split and results within2minutes (3maximum), appended after
proposal slide6. Three dense slides7–9 and a timed standalone/speaker-notes script
are prepared; original deck and frozen model artifacts preserved. Each added
slide was visually inspected via its layout preview. See SUBMISSION.md and
docs/presentations/MIDTERM_SCRIPT.md. No connector, new package, recording or
upload was needed/performed.

## Submission freeze — prior instruction

Close the current research/model iteration for submission. The exact state and
portable snapshot are in [SUBMISSION.md](SUBMISSION.md). Feature/model decisions
are in [FEATURES.md](FEATURES.md). Exponential town population potential with
5km/20km half-weight distances is the approved future addition; no town source
or column has been computed. Older options/trials are recorded without converting
proposed/excluded features into claimed experiments. No new training/tuning or
test-set evaluation is part of this freeze. Course-delivery preparation remains.

## Earlier follow-up: population feature and derived-column proposals

Added population_v1 county_population_2025 for all2,250ranked sites (2,263total)
using geographic county assignment and official Census Vintage2025 source. New
raw/harmonized/ML tables preserve provenance; two APIcounty/geographic disagreements
flagged. Density deferred: existing polygons lack official land-area values.
User then asked about towns and polynomial/distance weighting: propose standard
population-potential decay, especially exponential weights with fixed half-distance;
town source/computation not yet implemented. Additional derived columns and
source/timing/geometry checks: [population feature plan](docs/POPULATION_FEATURE_PLAN.md).

## Earlier follow-up: feature audit, improvement toward 75% and split explanation

Independent raw-to-ML recomputation found zero mismatches across all eight
features/2,250targets. Derived status/elevation/physical/history features tested
on development folds raised accuracy from65.44% to71.67% with a fixed sklearn
boosted comparator. The450-site original test was not rerun. XGBoost and correctly
dated historical augmentation are recommendations, not completed experiments.
Full feature coverage, join audit, exact split and next decisions:
[feature audit and experiments](docs/FEATURE_AUDIT_AND_NEXT_EXPERIMENTS.md).
Candidate inputs/provenance are in SQLite ml_feature_candidates research_v1.
Original frozen dataset/models remain unchanged;75% has not yet been reached.

## Locked request: two-model one-hour ML MVP

User approved the final scope on 2026-11-08: **scaled-sigmoid score regression**
and a **tree-based Low/Medium/High classifier**, implemented as a small random
forest. The [midterm results](docs/MVP_RESULTS.md) record the implementation.
Earlier logistic, ridge and forest-regression proposals are superseded; do not
silently restore them or expand the first-run model search.

Build and check a versioned SQLite ML layer for 2,250 latest scored open sites,
with about eight vetted features and at most two optional conditions. Preserve
both official numeric score and category targets, missingness, source lineage,
zero-remaining-well sites and raw/harmonized data. Thirteen unranked sites are
outside supervised evaluation. Score/category alignment and label counts have
been verified; feature population and semantic checks remain to implement.

Use one fixed group-aware 20% test holdout and three development folds. Fit
preprocessing inside folds. Tune three sigmoid regularization settings and four
forest depth/leaf settings (21 fold fits plus median/majority baselines).
Train sigmoid regression on normalized scores with MSE; evaluate score MAE/RMSE
and categories derived at 45/65. Train the classifier on actual categories;
evaluate macro F1, per-class/High recall and severe errors. Freeze choices,
refit both, test once, save both artifacts and a local prediction command.
The two models are independent; document disagreements rather than forcing
consistency. The sigmoid is one output unit, not a deep network or 101 classes.

Lecture evidence: 1a p34 scaled sigmoid, pp40/44 range, p9 MSE, p15 MAE;
1b diagnostics and CV. This score application is our adaptation of those pieces.
No XGBoost/boosting mention was found in the six PDFs' searchable text; verbal
coverage remains unknown. XGBoost, additional families, production/MIT/text
features and broader historical research are deferred.

User supplied `homework_1.ipynb` and `homework_2-1.ipynb`, requested matching methods
and packages, and explicitly requested `uv` for Python/modules. Both notebooks'
code/markdown were read without executing or modifying their TODO templates.
Homework 1: NumPy/Matplotlib, manual gradients and full-batch gradient descent.
Homework 2: NumPy helpers, PyTorch/Adam CNN training, scikit-learn digits data,
SciPy image rotation/correlation. The simple sigmoid fit now follows Homework 1
instead of SciPy L-BFGS-B. The midterm results record the training setup.
Created an isolated `uv` project with Python 3.12 and locked NumPy, Matplotlib,
scikit-learn dependencies. SciPy is transitive, not a selected direct optimizer.
See [setup evidence](docs/course_modeling_setup.md).

Status: **local ML MVP implemented and evaluated**. Frozen latest_v1 has 2,263
feature rows and 2,250 targets/splits; both models trained. See
[results and limitations](docs/MVP_RESULTS.md). Forest macroF1 .645, High recall
60.4%; sigmoid MAE8.83, score-derived High recall9.9%. No test-based retuning. Original notebooks stay
unchanged. The existing sibling deep-learning environments are not required.
The one-hour target covers data → both model evaluations → local prediction;
GUI integration/hosting follow. Keep data/leakage gates even if the estimate slips.

## Current steering: latest snapshot and three data layers

The user's latest instructions narrow the modeling feasibility work to the latest
data and defer broad longitudinal reconstruction. Exceptions explicitly reopened
are class-distribution comparisons, score/category alignment, historical numeric
GIS score availability, and threshold changes. New priority: ingest all source
data used in this project into SQLite raw tables, then build a harmonized layer.
The third ML layer will later define features, targets and train/validation/test
structures; do not silently turn the research availability matrices into ML tables.

| Follow-up request / question | Status / next action |
|---|---|
| Explain sites with/without wells remaining; can both be predicted? | Annual table has 933/964 sites respectively; zero remaining wells can retain history and cleanup work; latest GIS cohort being audited separately |
| Are zero-remaining-well sites generally lower priority? | No in the annual snapshot: High 266/964 (27.6%) versus 73/933 (7.8%); association does not explain causation or rank refresh practices |
| Is July 2025 the FY26/27 document's target date? Why pick 2025 and 2021? | Yes; 2025 was supplied latest annual table, 2021 was an accessible historical feasibility probe, not an optimized training-year selection |
| How comprehensive is the inspection export; which time windows were downloaded? | Existing full archive was used, with analysis-time cutoff filters; completeness audit deferred |
| Can inspections extend further back; are there overlapping downloads? | Deferred; retain provenance to assess duplicates and event/receipt/version history later |
| Which sites span multiple briefings; how do attributes/ranks change? | Previously found overlap; further longitudinal work deferred |
| Is priority a fixed 33/33/33 distribution requiring a whole-portfolio model? | No: score thresholds define classes; 2021 and 2025 proportions differ; latest GIS boundaries agree |
| Are numeric priority scores actually provided? | Yes in modern OWP GIS PrioritySc; annual PDFs show categories only |
| Double-check numeric score and category alignment | Independent raw DBF/Decimal audit: all 3,018 complete pairs align; all 2,250 ranked candidate open sites align; no within-site conflicts |
| Does GIS have the same coverage as FY26/27 annual table? | No: 1,871 of 1,897 annual IDs in current GIS; 26 absent; 368 shared sites have different current categories; keep snapshots separate |
| Can historical GIS numbers be retrieved? | Verified November 2025 archive has 2,299 complete numeric pairs; July 2019 GIS has only categories; earlier numeric history not established |
| Did category thresholds change? | Same 0–44 / 45–64 / 65–100 documented in 2018–2021 memos and 2023 report, and observed in 2025/2026 exports; weight/formula stability remains unverified |
| Have all tables been extracted? | Only two annual priority tables extracted so far; unrelated briefing expenditure/work tables are not extracted. All local tabular source datasets are being ingested in full |
| Use SQLite, with raw → harmonized → ML layers | Raw/harmonized complete and verified; source hashes/rows/snapshots retained; originals preserved; ML registry intentionally empty |
| Import all raw source data, then harmonize disparate formats/grains; build ML layer later | Done for all local tabular sources used: 46 raw tables / 67 components / 6,532,911 rows including 18 original BLOBs; native-grain harmonized entities/events and lineage validated |
| Explain the 6.53M count | Full native-grain exports, chiefly 4.59M inspection records and 1.36M monthly production records; not join multiplication or training sample count |
| Keep model small; identify readable/trainable features | Initial 8–12 physical/site/inspection features; no NLP, production optional/deferred; first current cohort2,250 sites |
| Will SQLite be slow at this size? | Complete raw/harmonized DB~4.5GiB; ~0.4ms latest-label lookup and~3ms latest distribution query locally; bulk preparation/integrity checks run offline |

The candidate latest operational population is November 2026 GIS Location IDs
with Planned/In_Progress status, excluding any Completed/Federal status: 2,263
sites, 2,250 scored/ranked and 13 unranked. This population is not the July 2025
annual target table. A retrieval-date snapshot is not an individual rank's
assignment date. No classifier has been trained.

## Outcome and working scope

Determine whether Colorado's official Low / Medium / High orphan-site priority
labels can be learned from defensible site attributes known at each ranking date.
Produce an evidence-backed data specification and evaluation design before the
implementation plan is finalized. The core product is classification with an
explainable data/model backend. A well explorer is an optional browsing feature.
The team's v5 proposal describes approximation of historical staff decisions,
not independent measurement of environmental risk or autonomous plugging orders.

## User requests and progress

| Request | Status | Evidence / remaining action |
|---|---|---|
| Read machine handoff, project instructions, syllabus, and new material | Done | Original handoff; October local research; both course PDFs; v5 DOCX/deck; app source reviewed |
| Summarize team intent for correction | Recorded; open to user correction | Working scope above; distinguish team proposal from our research recommendations |
| Organize `pkg-amlp`, preserve contents, remove intake directory | Done | Four original files moved and hashed; 13 app files extracted and hashed; empty directory removed; intake manifest below |
| Update handoff and create useful root documentation | Done | HANDOFF, README, PLAN, this tracker, course reference and detailed feasibility report created/updated |
| Assess teammate's data preparation; decide whether to start over | Initial audit done | Useful identifier mappings and display aggregates verified; no labels/model; training features must be rebuilt from raw, dated records |
| Check useful predictor attributes rather than merely IDs/counts | Coverage pass done; semantic/history validation open | GIS age/depth, MIT measurements/approval fields, spill bounds, condition/equipment codes and production audited; see report |
| Locate online Colorado sources and check local downloads | Done for this pass | Existing inputs found; GIS, two briefing PDFs and two production ZIPs acquired; 2020 standalone PDF retrieval still open |
| Find older analysis with about 1,000 usable sites | Done | September GIS audit: 1,072 site groups with any spud date, 1,336 with any measured depth, 988 non-federal positive-unplugged groups ranked; these are different denominators |
| Redo feasibility with additional features | First reassessment done | Full report, target-led availability CSVs, class-specific counts, crosswalk exceptions and reproducible audit scripts saved |
| Match data grain to official Site/Priority targets, extracting FY26/27 first | Done for two target snapshots | 1,897 July 2025 and 547 July 2021 unique sites; output cardinality/key checks pass |
| Explore older priority years and attributes as known then | Pilot done; exact historical versions open | July 2021 target-led audit and 2020 production probe completed; July 2020 source found but local PDF download timed out |
| Record requests, progress, investigated/deeper leads thoroughly | Active | This file, manifests, target CSV, audit outputs, handoff, and final feasibility report |
| Reconsider teammate explorer as optional customer convenience | Recorded | Preserve candidate; do not make its inventory or UI dictate training/product scope |
| Explain how joins are reusable if populations/grains differ | Clarified | App and target both use site Location ID; 886 IDs overlap, populations/dates differ; reuse only independently verified links and techniques |

## Verified findings so far

- The original root `README.md` and `handoff.md` were empty. The substantial
  historical handoff is `orphan_well_project_handoff/HANDOFF.md`. This directory
  is not currently a Git repository; no project-level lockfile/test/deployment
  setup existed before intake. Candidate app requirements are in its folder.
- The package proposal and deck select official priority classification as the
  working project direction. Older future-event prediction and other-domain
  explorations remain historical alternatives, not the active implementation.
- Explorer data has 1,302 USGS Colorado wells grouped into 1,281 Location IDs.
  Its well-to-site map agrees exactly with the supplied USGS identifiers.
  Inspection and six child-table count summaries reproduce from the raw data.
  It has no official rank file, predictions, trained model, or shared inference API.
- Historical inspection locations agree with the USGS site for 1,265 of 1,267
  comparable wells; only 1,262 have an exact single-site match. Two never match
  and three have multiple recorded sites. Eleven matched inspection documents
  span multiple current USGS sites. Treat these as attribution review cases.
- The FY26/27 briefing was published 2025-12-02; its Table 4 is **as of
  2025-07-01**. Extracted PDF pages 80–108 contain **1,897 unique sites**:
  Low 742, Medium 816, High 339. Source counts are contiguous and the table's
  remaining-well sum is 948, agreeing with the report narrative.
- That table includes 933 sites with wells left to plug and 964 with none.
  Zero remaining wells does not imply no remaining remediation/reclamation work.
  The annual list explicitly excludes federal/tribal jurisdiction sites.
- Explorer/target overlap is 886 Location IDs; 1,011 target sites are absent
  from the explorer, and 395 explorer sites are absent from this target snapshot.
  All 886 overlapping target sites have remaining wells. This is a substantial
  population/snapshot difference, not a different row grain.
- OWP and well GIS ZIPs are now local. They are November 2026 snapshots and
  contain official rank fields, basin/counts, spud dates, measured/vertical
  depth, well class/status, ground elevation, and location identifiers. Their
  present-day fields are not automatically valid July 2025 or July 2020 inputs.
- Raw MIT includes casing/tubing measurements, loss/gain and test-time well status,
  but only 149 current-USGS orphan wells have MIT history. Raw spill quantities
  are richer than the explorer's summaries. Nonblank does not mean validated.

### Completed reassessment and corrections

- [Detailed report](docs/site_priority_feasibility_2026-11-08.md) and reproducible
  target/site/production audit scripts are now saved. Current-GIS covariates and
  dated event fields are explicitly separate; target grain is preserved.
- July 2025: 1,632 sites have pre-snapshot inspections; 1,578 have historical
  API associations; 1,424 have both current-GIS age/depth through those APIs
  (1,393 after excluding shared-target API cases); 312 have spill-bound categories;
  1,291 have equipment/condition codes; 214 have MIT with availability evidence.
- July 2021: extracted 547 sites, Low 94 / Medium 331 / High 122, remaining wells
  236; 462 have pre-snapshot inspections, 378 both current age/depth through
  historical APIs, 129 spill-bound categories and 85 dated MIT records at site level.
- The two snapshots have 479 shared sites, 182 rank changes and 1,965 unique
  sites across 2,444 site-years. This does not establish annual continuity.
- Production archives are fully downloaded. Eligible prior-calendar-year reports
  cover 82 July 2021 sites and 59 July 2025 sites; 838 linked 2020 rows violate
  the 2021 cutoff. Most pressure columns are empty for these matched sites.
- Important semantic correction: MIT `WellTestStatus` is **well operational
  status during testing**, not pass/fail. `FormStatus` is approval status;
  validate its failure semantics. Metadata warns failed tests were not accepted
  by the pre-March-2015 system. A binary physical-failure feature is not yet validated.
- `SpillAmount` is an inequality category, not an exact numeric volume. Numeric
  environmental volumes are much sparser. Do not equate `PlugDepth` with total depth.
- Independent review checked both target extractions, cardinality, date cutoffs
  and parsing; remaining limitations are explicit rather than silently imputed.

## Research sequence and acceptance gates

1. **Targets and population.** Preserve source PDF/table provenance. Verify
   unique site/date keys, class counts, source count continuity, and totals.
   Compare all ranked sites with the remaining-unplugged subset; document the
   product question before adopting either cohort. Do not restrict historical
   cohorts to wells surviving in the current USGS inventory.
2. **Identifiers and attribution.** Use Location ID for the target. Audit
   current GIS `Loc_ID`, OWP `(TypeID, SiteID)`, historical inspection Location ID,
   normalized API10 and facility identifiers separately. Never join an arbitrary
   TypeID's numeric SiteID to Location ID. Preserve one-to-many relationships,
   crosswalk dates, collisions, shared documents and unmatched targets.
3. **Features and time.** Distinguish immutable/physical attributes, dated events,
   current state, and record availability. For each feature report its units,
   source fields, temporal rule, missingness, plausibility and site aggregation.
   Test spud-derived ages, depths, well types/classes, dated integrity results,
   spill magnitude/type, condition findings and appropriately dated production.
   Counts/recency are secondary signals, not evidence of physical risk by themselves.
4. **Coverage and selection.** Report class-specific target coverage and joint
   usable-feature coverage, not independent marginal counts alone. Compare
   historical site associations with current location mappings. Expose missing
   measurements rather than treating missing as a pass, zero spill or zero risk.
5. **Historical expansion.** For each year locate the actual ranking snapshot,
   reconstruct as-of features using event/receipt timestamps where possible,
   and document fields for which historical versions are unavailable.
   Quantify site overlap and rank transitions before promising a larger panel.
6. **Evaluation design.** Specify new-site generalization versus re-ranking
   known sites. Use temporal holdouts, with site/project/operator grouping or
   sensitivity checks appropriate to the claim. Keep repeated site-years and
   related wells from silently becoming independent examples. Exclude
   `PrioritySc`, current priority labels, IDs and any target-derived proxies.
7. **Decision gate.** Recommend proceed/narrow/collect more evidence with exact
   blockers. A coverage audit is not evidence of predictive performance. No
   model training or backend architecture commitment is part of this research pass.

## Leads for deeper investigation

| Lead | Investigated | Next useful check |
|---|---|---|
| OWP/well GIS | September audit located; new ZIPs downloaded/parsed | Reconcile current site/well mappings with historical target membership; assess depth backfill and physical units |
| FY26/27 annual list | Extracted, validated and target-led coverage audited | Decide full-site versus remaining-unplugged workflow using class/coverage effects |
| Older JBC index, 17 fiscal years | Supplied link index reviewed | Briefing year is not ranking date; some older briefings omit target tables |
| State Publications Library standalone annual lists | 2018–2022 index and 2020 source found; direct/browser retrieval timed out | Obtain FY2020 PDF; the local FY22/23 briefing already supplies a verified 2021 target table |
| Inspection CSVs | Pre-snapshot site joins and child coverage audited for 2021/2025 | Resolve shared API/site history; validate status/condition meanings and text revision limitations |
| MIT | Site coverage and availability timestamps audited; metadata read | Measurement units and approval/failure meaning; exact version availability and early-failure omissions |
| Historical annual production CSVs | 2020/2024 ZIPs downloaded and joined with report/acceptance cutoffs | Broader historic years if justified; revision/formation/sidetrack semantics before quantity totals |
| Population and environmental GIS context | Proposed by v5; not joined | Obtain dated census/geographic layers if needed; avoid unnecessary services/dependencies |
| Historical GIS snapshots/version archives | Not established | Check regulator/state-library archive offerings before treating current mutable fields as historical |
| Second teammate's separate explorer | Mentioned by user; not supplied | Compare only after core data/model scope is settled; do not assume package contains that separate app |
| Backend and model | Not implemented | Wait for research gates; define stable site/date feature and prediction interfaces first |

## Evidence index

- [Package preservation and raw-input audit](docs/intake/2026-11-08_manifest.json)
- [GIS downloads and hashes](docs/intake/2026-11-08_colorado_downloads.json)
- [November GIS availability audit](docs/intake/2026-11-08_colorado_gis_audit.json)
- [FY26/27 PDF download and hash](docs/intake/2026-11-08_fy2026-27_download.json)
- [Target extraction checks](data/processed/feasibility_2026-11-08/target_extraction_checks.json)
- [Extracted target CSV](data/processed/feasibility_2026-11-08/fy2026_27_priority_targets.csv)
- [Full reassessment](docs/site_priority_feasibility_2026-11-08.md)
- [Site feature audit](data/processed/feasibility_2026-11-08/site_feature_checks.json)
- [Historical 2021 audit](data/processed/feasibility_2026-11-08/historical_2021/site_feature_checks.json)
- [Production audit](data/processed/feasibility_2026-11-08/production_feature_checks.json)
- [Production downloads](docs/intake/2026-11-08_production_downloads.json)
- [Final verification](docs/intake/2026-11-08_verification.json)
- [SQLite layers](DATA_LAYERS.md) and [integration checks](docs/intake/2026-11-08_sqlite_integration_checks.json)
- [Latest score/coverage findings](docs/latest_model_feasibility.md)
- [2021/2025 site overlap](data/processed/feasibility_2026-11-08/panel_overlap_checks.json)
- [Earlier feasibility](docs/orphaned_well_feasibility.md) and
  [machine-readable September evidence](docs/orphaned_well_access_checks.json)
- [October follow-up comparison](docs/orphaned_well_project_comparison.md)
- [Supplied briefing index](docs/research/amlp_colorado_budget_briefings.md)
- [Course instructions](docs/aai_project.pdf) and [syllabus](docs/AAI_Syllabus_Stevens_F26.pdf)

## Boundaries and open decisions

The earlier research pass changed no application code or dependencies. The
subsequent authorized MVP added uv-managed dependencies and model/prediction code,
built the ML layer and trained both models; no site was published. Originals are preserved. Final cohort, historical year
coverage, exact feature set, GUI, backend framework and team responsibility
assignments remain unsettled. Source/date and grain checks are prerequisites,
not reasons to discard existing research or start every data join from scratch.
