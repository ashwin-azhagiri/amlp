# Model improvement research

Started December 9, 2026. This records what was tried after the 19-input
classifier `latest_v2` was selected, what each experiment showed, and why each
decision was made. The 19-input model's own results are in
[CLASSIFIER_V2_RESULTS.md](../CLASSIFIER_V2_RESULTS.md).

## Summary

- The current model is `latest_v3`: the 19 inputs plus distance to the nearest
  town and surface ownership, 22 inputs in all. It scores 73.26% in development
  cross-validation against 72.04% for the 19 inputs. The goal is 75%.
- Changing the method does not help. Regularized boosted trees tie with the
  current recipe. A score model, a forest, neural networks, an SVM and logistic
  regression all score lower.
- Adding information helps more than changing the method. Every model scores 1
  to 2 points higher on 22 inputs than on 19.
- Most of the factors the state scores are absent from the model. Inspection
  findings already in the database cover several of them and are the next
  thing to build.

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

Script: `scripts/compare_research_v2.py`. Results:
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

Script: `scripts/compare_methods_round2.py`. Results:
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
  error is 5.4 score points, against 8.8 for the Midterm score model. Its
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

## Next

- **Inspection findings.** Inspection records carry a result code:
  satisfactory, unsatisfactory or violation. For the sites in the model there
  are 529 unsatisfactory and 31 violation stormwater findings, 277
  unsatisfactory tank or berm findings, 182 unsatisfactory or violation pit
  findings, and 551 for idle wells. These map onto the state's stormwater and
  surface-equipment factors and need no new download.
- **Public data for the remaining factors.** Being checked: the
  disproportionately impacted community layer, fine-grained population,
  distance to water and wetlands, and further ECMC downloads.
- **Follow-ups held for later.** Score-model cut-offs tuned to stop it
  under-calling High. The 7-leaf setting, for its smaller overfitting gap.
  Training data from older official lists.
