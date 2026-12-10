# Model improvement research

Started December 9, 2026. This records what was tried after the 19-input
classifier `latest_v2` was selected, what each experiment showed, and why each
decision was made. The 19-input model's own results are in
[CLASSIFIER_V2_RESULTS.md](../CLASSIFIER_V2_RESULTS.md).

## Summary

- The current model is `latest_v3`: the 19 inputs plus distance to the nearest
  town and surface ownership, 22 inputs in all. It scores 73.26% in development
  cross-validation against 72.04% for the 19 inputs. Scored once on the 450
  held-out sites after it was chosen, it reaches 75.33%, meeting the 75% goal
  narrowly.
- Changing the method does not help. Regularized boosted trees tie with the
  current recipe. A score model, a forest, neural networks, an SVM and logistic
  regression all score lower.
- Adding information helps more than changing the method. Every model scores 1
  to 2 points higher on 22 inputs than on 19.
- Most of the factors the state scores are absent from the model. Inspection
  findings and community context were built to cover several of them, and
  neither improved accuracy.
- An input for how long a site has been on the official list raised accuracy
  to 74.23%. It was removed, because it works by teaching the model that new
  sites are ranked Low.

## How results are measured

Every comparison uses the 1,800 development sites only. The 450 held-out sites
and the December data are not read. They are kept for one final check of the
finished model.

Each configuration is scored on the same 33 splits: the three stored folds and
ten repeats of stratified three-fold with seeds 0 to 9. Figures below are means
over the 30 repeated splits unless stated. One 600-site check is accurate to
about two points, and the repeated splits overlap, so differences under about
half a point are unresolved.

## Round 1: candidate features

Script: `training/research/compare_research_v2.py`. Results:
`artifacts/feature_research_v2/development_comparison.json`.

A development-only look at the 19-input model's errors motivated the round.
Ground elevation was its second most important input and behaved as location
bands, with High share near 6% below 3,800 ft, 30% between 5,000 and 6,400 ft
and 16% near 7,700 ft. The model had no direct measure of location or
population. Inspection counts had no measured importance.

| Added to the 19 inputs | Accuracy | Gain in points | High recall gain | Splits better, of 30 |
| --- | ---: | ---: | ---: | ---: |
| Nothing | 72.04% | | | |
| F1 town population potential, 5 km and 20 km | 72.38% | +0.33 | +1.4 | 20 |
| F2 distance to nearest place and nearest city | 73.02% | +0.98 | +0.9 | 20 |
| F3 county population | 72.33% | +0.29 | +1.0 | 17 |
| F4 surface ownership | 72.53% | +0.49 | +0.1 | 24 |
| F7 inspection equipment flags | 72.02% | -0.03 | +0.4 | 14 |
| F10 days since last corrective action | 71.73% | -0.31 | -0.6 | 12 |
| All six blocks, 30 inputs | 73.36% | +1.32 | +1.3 | 24 |
| F2 and F4, 22 inputs (`latest_v3`) | 73.26% | +1.22 | +1.1 | 24 |

Decisions:

- **Keep F2 and F4.** They carry nearly all of the gain. The 22-input set is
  0.10 points behind all 30 inputs, which is inside the noise.
- **Drop fraction of wells remaining.** Its values are 0 or 1 at all but one
  site, so it repeats the remaining-wells input.
- **Keep tank battery out.** It is blank for all 13 unranked sites and for
  every site whose program well count is zero. A blank goes with High 3% of the
  time. The field reflects program bookkeeping, and a model given it would
  steer unranked sites away from High for that reason.
- **The equipment flags did not help.** They record that an inspection form
  section exists, and they track the year of the last inspection. They ignore
  the result code. See "Next" below.

Site coordinates: 197 sites have more than one coordinate row. The point with
the highest latitude is used, with ties broken by the highest longitude. The
largest gap between a site's points is 1.89 km.

Town data: 2020 Census incorporated places and Census designated places for
Colorado and its seven neighboring states, 4,187 places, from the Census
Bureau's TIGERweb service. The files are in `data/raw/us_census/2020_places/`.

## Round 2: methods

Script: `training/research/compare_methods_round2.py`. Results:
`artifacts/method_research_v1/development_comparison.json`.

Seven models were fixed in advance, with four regularization settings and two
network sizes, on both input sets. The reference reproduced its saved results.

| Model, 22 inputs | Accuracy | Change in points | High recall | Training accuracy | Source |
| --- | ---: | ---: | ---: | ---: | --- |
| R1 boosted classifier, current recipe | 73.26% | | 72.7% | 96.9% | November exploration |
| R3c boosted, 7 leaves and minimum leaf 40 | 73.52% | +0.26 | 74.1% | 87.7% | Lecture 1b regularization |
| R3b boosted, minimum leaf 40 | 73.50% | +0.24 | 72.4% | 96.0% | Lecture 1b |
| R3a boosted, 7 leaves | 73.32% | +0.06 | 74.0% | 88.3% | Lecture 1b |
| R2 boosted score regressor, cut at 45 and 65 | 72.64% | -0.62 | 66.3% | 80.7% | Our idea |
| R3d boosted, regularized with early stopping | 72.61% | -0.65 | 73.8% | 84.0% | Lecture 1b |
| R4 random forest | 72.36% | -0.91 | 71.4% | 84.6% | Lecture 1a |
| R7b neural network, 64 and 32 units | 69.76% | -3.50 | 71.7% | 78.3% | Lectures 1a, 1b |
| R6 support vector machine | 69.49% | -3.77 | 68.2% | 77.3% | Lecture 1a |
| R7a neural network, 32 units | 67.67% | -5.59 | 70.2% | 74.3% | Lectures 1a, 1b |
| R5 logistic regression | 64.89% | -8.37 | 71.2% | 68.9% | Lecture 1a |

On the 19 inputs the order is the same and every model is 1 to 2 points lower.

Findings:

- **Regularizing ties on accuracy.** The best setting gains 0.26 points and
  wins on 14 of 30 splits. It raises High recall by 1.4 points and cuts the gap
  between training and unseen accuracy from 24 points to 14.
- **The score model predicts scores well and categories worse.** Its mean
  error is 5.4 score points, against 8.8 for the first score model. Its
  predictions pull toward the middle, so it labels 19.7% of sites High against
  22.4% for the classifier, and High recall falls to 66%.
- **The course's main methods trail by 3.5 to 8.4 points.** None beat the
  boosted trees on more than 2 of 30 splits. This matches lecture 1a p52 on
  staying shallow with limited data, and 2a p45 on tabular data.

Decision: keep `latest_v3` unchanged. No method earned a switch.

## How Colorado scores a site

The factor list is published. The weights and the formula are not.

Sources:

- **S1.** IOGCC prioritization report, file dated July 10, 2023, Colorado
  section, PDF page 10.
  <https://oklahoma.gov/content/dam/ok/en/iogcc/documents/publications/prioritization_report_7.10.23.pdf#page=10>
- **S2.** Colorado Joint Budget Committee FY2026-27 briefing, "Prioritized Site
  List". Local text: `data/interim/colorado_jbc/fy2026-27/page_049.txt`.

| Factor | Sub-score (S1) | In the model? |
| --- | --- | --- |
| Years in service | 1 to 5 | Yes, well age |
| Population density and urbanization | 1 to 5 | Partly, town distance |
| Environmental factors | 1 to 5, bins not given | No |
| Disproportionately impacted community | Flag, points not stated | No |
| Venting or leaking well | 0 to 3 | No |
| Bradenhead pressure | 0 to 3 | No |
| Mechanical integrity test | 0 to 3 | No |
| Surface equipment | 0 to 3 | No |
| Spill or release count and magnitude | Magnitude 0 to 5 | Count only |
| Pit surface area, offline flowline length, working depth | Recorded, scoring unclear | Depth only |
| Stormwater | 0 to 3 | No |
| Weeds | 0 to 3 | No |
| Wildlife, livestock or vegetation impacts | 0 to 3 | No |
| Site access, complaints, year added to the list | Not stated | No |

S1 says the raw score "is normalized to a 0-100 scale", with below 45 Low, 45
to 64 Medium, and 65 or above High. S2 says sites "are grouped by Location ID".
The engineering factors are per well, and how wells roll up to a site score is
not stated.

Not found: the weights, the maximum raw score, the bins for the three 1 to 5
scores, and whether the complaint, access and community items add points. The
state's own website refused automated access, so its annual reports were not
read. S1 describes 2023 practice and S2 does not mention the community flag.

## Round 3: inspection findings, community context, and a removed input

Script: `training/research/compare_research_v3.py`. Results:
`artifacts/feature_research_v3/development_comparison.json`.

Four blocks were built to mirror the state's factors. F16 was later removed.

- **F13 findings by kind.** Inspections with an unsatisfactory or violation
  item, counted for site condition, stormwater, tank berms, pits and idle
  wells. 886 sites have at least one.
- **F14 findings summary.** Total such inspections, their share of all
  inspections, violations, days since the last one, and inadequate or failed
  stormwater controls.
- **F15 community context.** From Colorado's disproportionately impacted
  community layer (CDPHE, November 2024, one polygon per 2020 Census block
  group): community flag count, EnviroScreen percentile, population density,
  floodplain share and an impaired-streams index. Files are in
  `data/raw/colorado_cdphe/di_communities_2024_11/`. 101 sites on tribal land
  in the San Juan basin fall outside the layer and stay blank.
- **F16 years on the official list (removed).** 2026 minus the year of the earliest
  held list containing the site (2019, 2021 or 2025). It reads only whether a
  site appears, never an earlier category or score. The 2020 and 2022 to 2024
  lists are not held, so the values are 0, 1, 5 and 7.

| Added to the 22 inputs | Inputs | Accuracy | Gain in points | High recall gain | Splits better, of 30 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Nothing (`latest_v3`) | 22 | 73.26% | | | |
| F13 findings by kind | 27 | 73.45% | +0.19 | -0.3 | 17 |
| F14 findings summary | 27 | 72.99% | -0.27 | -0.9 | 8 |
| F15 community context | 27 | 73.39% | +0.13 | -0.1 | 15 |
| F16 years on the list (removed) | 23 | 74.23% | +0.97 | 0.0 | 23 |
| F13 and F14 | 32 | 73.27% | +0.01 | -0.4 | 15 |
| F15 and F16 | 28 | 74.21% | +0.94 | -0.1 | 20 |
| All four | 38 | 74.03% | +0.77 | -0.5 | 21 |

Findings:

- **Years on the list is the only block that raises accuracy.** It gains 0.97
  points and wins on 23 of 30 splits. See below for why it was removed.
- **Inspection findings add nothing.** This was the main hypothesis from the
  scoring-factor research and it did not hold. The state says it scores
  stormwater and surface-equipment problems, but the recorded inspection codes
  do not help predict the category beyond what the model already has.
- **Community context adds nothing.** Town distance already carries the
  location signal, and the community flag does not separate the categories.

Decision: keep `latest_v3`. None of F13, F14 or F15 is used.

F16 met the keep rule, and a 23-input model was briefly saved as `latest_v4`.
Ashwin removed both on December 9. The input describes how long a site has
been in the program, and says nothing about the site itself. The official
category tracks it closely. On development sites:

| Years on the list | Sites | Low | Medium | High |
| --- | ---: | ---: | ---: | ---: |
| 0, new in 2026 | 246 | 72% | 26% | 2% |
| 1, first seen in 2025 | 1,145 | 37% | 47% | 16% |
| 5, first seen in 2021 | 111 | 4% | 52% | 44% |
| 7, first seen in 2019 | 298 | 1% | 41% | 58% |

New sites are nearly always ranked Low, so a model given this input learns
"new means Low". 12 of the 13 unranked sites are new, and the 23-input model
predicted Low for 7 of the 13, against 3 for `latest_v3`. The gain came from
program history, and it pushed the model toward Low for exactly the sites the
review queue exists to examine. Tank battery was kept out in round 1 for the
same reason. The feature code, the model and its training script were
deleted. The saved round 3 results still hold the F16 rows as a record.

Rule going forward: an input must describe the site or its surroundings. Its
history in the program does not count.

## Next

- **Public data not yet used.** All respond without a key. Spill reports with
  volumes and impact flags (`Spills.zip`, 21,542 rows). Complaint records
  (7,104 rows). Wildlife habitat, floodplain and water-supply layers, which
  are large and in geodatabase format. USGS streams and USFWS wetlands, 0.6 to
  1 GB each. The risk-based inspection document that defines the state's 1 to
  5 scores could not be retrieved.
- **Follow-ups held for later.** Score-model cut-offs tuned to stop it
  under-calling High. The 7-leaf setting, for its smaller overfitting gap.
  Training data from older official lists.
