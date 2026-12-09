# Project comparison after the Colorado handoff

Assessment date: October 4, 2026. This combines the teammate's imported handoff, earlier dataset-access audits, and bounded read-only inspection of the supplied files. No model has been trained or evaluated. Dataset size does not establish predictive signal.

## Recommendation

For a team retaining the orphan-well domain, Colorado remains the most practical starting point. After checking the actual course requirements and subsequent inspection coverage, official priority classification is a reasonable first choice for completing the class application, subject to feature joins and a realistic evaluation. The assignment explicitly permits predictive analytics and automation. Existing historical rankings are suitable supervised targets; their availability does not by itself negate the value of automating initial assessment or identifying cases requiring review. Staff time savings remain a hypothesis to investigate.

Predicting a clearly defined finding at a subsequent inspection would offer a distinct operational contribution and is worth retaining as an extension. The newly supplied inspection data resolve an access gap, but observed follow-up and label validity are more limited than the handoff's blanket "enough data" claim suggests. The earlier methane, groundwater and national-cost options have additional unresolved gates and do not currently provide an obviously superior Colorado project. This is a recommendation, not a recorded team selection.

If changing domains is acceptable, building electricity forecasting provides a clearer measured target and a straightforward temporal evaluation. SciFact has the strongest previously verified complete data download among the broader alternatives. These are lower data-integration-risk alternatives, rather than demonstrated better-performing models.

## Candidate comparison

| Option | Verified or reported data position | Main limitation | Assessment |
|---|---|---|---|
| Future Colorado inspection finding | Supplied 2026 CSV has 1,302 Colorado orphan wells; handoff reports 1,269 with inspection history. Child tables contain descriptions/actions. | Exact label, historical cohort, observation coverage and site attribution remain unresolved; narrow spills target is small. | Most meaningful Colorado question if label audit succeeds. |
| Official Colorado priority classification | Earlier parsed GIS audit found 988 non-federal site groups with positive unplugged-well counts, all ranked; machine-readable `PriorityRk` and `PrioritySc` exist. | Already-ranked sites do not demonstrate a missing-label need. Features must predate ranking; exclude the score that directly determines the class. | Simplest Colorado fallback; describe as historical decision approximation. |
| Colorado measured methane | Published study has 206 unplugged wells; public export lists ID, status and emission. | API crosswalk unverified; study reports no significant simple correlations with tested age/depth/production attributes. | Small pilot possible; no stronger completion case yet. |
| Louisiana measured methane | Earlier download parsed 132 distinct wells with spud/last-production dates, depth, product type and measured flow together. | Small regional sample; units/methods require review, and Colorado transfer is unvalidated. | Best compact physical-target alternative if changing state is acceptable. |
| National reported cleanup cost | Earlier DOI-layer audit counted 12,018 positive-cost reporting rows. | Mixed intervention scope, estimated/allocated costs, missing engineering features and project grouping. | Attractive longer-term direction; additional work for this class. |
| Groundwater chemistry | Earlier prejoined-release audit retained 96 distinct exact-`Well` stations with chloride samples from 2020 onward, nationwide. | Sparse recent observations, missing source quality flags, additional spatial features; nearby chemistry does not identify the responsible well. | Better framed as sampling support; larger preparation burden. |

Counts come from different populations and dates and should not be compared as equivalent independent training examples.

## Historical inspection coverage versus usable follow-up

A subsequent read-only streaming audit reproduced 1,302 Colorado wells, 1,269 with inspection history and 1,263 with pre-2023 history. It also established the previously missing follow-up denominator:

| Outcome observation window | Wells with pre-2023 history and later inspection | With any corrective-action row | With any composite child row |
|---|---:|---:|---:|
| Calendar 2023 | 424 | 167 | 97 |
| Calendar 2023–2024 | 515 | 199 | 149 |
| 2023 through available September 2026 data | 601 | 202 | 164 |

For the last window, 662 wells with earlier history have no subsequent observed inspection. They cannot become confirmed negatives. The handoff's 202/164 counts reproduce exactly but remain raw child-table-presence counts. The two categories overlap and do not represent 366 separate positive wells. Even observed wells without a child row require inspection-scope checks before treating them as negative examples.

The 149 wells with MIT records and 85/171/279 with Environmental/Spills/Bradenheads rows are sparse source-specific coverage counts. They do not imply that only those wells have any inspection history. A model can use broader pre-cutoff well and inspection-history features, with missing specialist measurements represented explicitly. Absence of a measurement must not be interpreted as a successful test or a zero measurement.

There are 302 inspection documents linking multiple current orphan wells. Repeated observations and related wells need grouping; 7,748 well/document rows are not 7,748 independent wells. Aggregate evidence and limitations are preserved in [orphaned_well_inspection_followup_checks.json](orphaned_well_inspection_followup_checks.json).

Hundreds of observed wells may support a modest model after clean labels and site grouping are established. The counts alone do not establish model feasibility or predictive signal. Similarly, Louisiana's 132 measured wells can support a small, tightly scoped regression experiment; they do not establish a dependable operational ranking model. Few predictors, restrained model selection and honest independent/grouped validation matter more than merely fitting an estimator.

## New spill-label check

A read-only audit joined Colorado API10 identifiers in the supplied USGS CSV to inspection `WellInfo.csv` document numbers, then inspected the complete `Spills.csv` table. It used standard-library CSV/ZIP parsing and did not execute the imported feasibility script.

| Scope | Spill rows | Distinct documents | Distinct current orphan wells |
|---|---:|---:|---:|
| All matched spill records | 443 | 313 | 171 |
| Nonblank substance description and corrective-action text | 424 | 295 | 165 |
| Matched records dated January 1, 2023 onward | 60 | 39 | 23 |
| Description and action, January 1, 2023 onward | 57 | 36 | 22 |

The full spill table has 6,570 rows. Matched inspection dates span March 14, 2012 through June 11, 2025. The 57 post-cutoff description/action records consist of 44 records in 2023, 11 in 2024 and two in 2025.

These are candidate documentation labels. Actions can concern residual staining or an existing condition; repeated documents can describe the same problem. Counts precede the handoff's pre-cutoff eligibility restriction. Current 2026 orphan status does not establish orphan status in 2023.

Nine of the 313 matching documents link to multiple current orphan wells; 24 link to multiple wells of any status. Among the 36 post-cutoff description/action documents, four link to two wells overall. None links to multiple current orphan wells. A finding could concern another well or a shared site. Documents are not verified independent sites.

An earlier bounded first-1,000-row check also found that Environmental and Bradenheads table presence often lacked explicit corrective-action information. That ordered sample is not representative of the orphan cohort and should not be used to estimate adverse-event prevalence. It does demonstrate why the imported composite flag needs semantic validation.

## A stronger experiment if future labels work

Ask whether information available before an inspection predicts a defined action-requiring finding at a subsequent inspection. Decide whether the observation is a well, site or inspection episode based on attribution in the source records. Deduplicate carry-over findings or explicitly frame the target as persistent action requirements.

Use only information available at prediction time. Require later observation to assign a negative label; uninspected wells remain unlabeled. Evaluate future periods while keeping related sites/documents together. Compare against prior-finding/history baselines and, if an appropriately dated historical ranking exists, the state's priority categories. The current ranking snapshot cannot serve as a pre-2023 predictor.

The useful question is whether the model improves inspection planning beyond existing information. The experiment would establish prediction of documented findings within the observed population; inspection selection and transfer to unobserved sites need explicit discussion. A cleanup-benefit or health-impact claim would need different evidence.

## Broader alternatives

- **Building electricity forecasting:** the official Building Data Genome 2 publication/repository describes 3,053 energy meters from 1,636 buildings with two years of hourly readings. Earlier local research parsed building metadata and a byte range of the cleaned electricity file. Raw readings have not been audited. A manageable project would use a subset of electricity meters, predict future consumption, compare with same-hour-last-week baselines, and demonstrate a facilities dashboard. Do not call forecast residuals verified equipment faults or measured savings.
- **Scientific claim evidence retrieval with SciFact:** earlier research downloaded and parsed the complete official archive: 809 training claims, 300 development claims and 5,183 abstracts. A retrieval-plus-stance application has direct benchmark labels. It must report evidence within its corpus and cannot establish scientific consensus. Public test labels are absent.

## Evidence and sources

- [Imported handoff](../archives/orphan_well_project_handoff/HANDOFF.md) and [inspection input archive](../archives/orphan_well_project_handoff/original_inputs/Inspections_csv.zip).
- [Earlier Colorado audit](orphaned_well_access_checks.json), [national outcome audit](orphaned_well_national_followup.md), and [groundwater coverage audit](research/early-exploration/groundwater_recent_coverage_checks.json).
- Colorado [OWP GIS](https://ecmc.state.co.us/documents/data/downloads/gis/OWP_SHP.ZIP) and [well-spot GIS](https://ecmc.state.co.us/documents/data/downloads/gis/WELLS_SHP.ZIP): prior actual archive parses; no new GIS snapshot downloaded for this comparison.
- Colorado methane [dataset](https://datadryad.org/dataset/doi:10.5061/dryad.sf7m0cgc7) and [paper, section 3.3](https://energy.colostate.edu/wp-content/uploads/sites/28/2024/03/Methane-emissions-from-abandoned-oil-and-gas-wells-in-Colorado_STE.pdf): publisher documentation rechecked for this comparison; public CSV crosswalk remains unresolved.
- Louisiana [data](https://doi.org/10.5281/zenodo.13646591) and [metadata](https://doi.org/10.5281/zenodo.14827015): prior actual XLSX parse.
- DOI [Maps & Data](https://www.doi.gov/orphanedwells/maps-data) and [May 2026 reporting template](https://www.doi.gov/sites/default/files/data/owpo-data-reporting-template00120260504.xlsx): reporting definitions audited previously; source page rechecked for this comparison.
- Building Data Genome 2 [publisher repository](https://github.com/buds-lab/building-data-genome-project-2) and SciFact [publisher repository](https://github.com/allenai/scifact): rechecked for this comparison. Prior access evidence is in [dataset_access_checks.json](research/early-exploration/dataset_access_checks.json).

No dependencies installed, archive files modified, model scripts executed, external messages sent, or deployments performed. New evidence consists of read-only dataset checks and this comparison document.
