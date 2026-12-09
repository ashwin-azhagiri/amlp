# Orphaned Oil & Gas Well AI Project — Handoff

## 1. Purpose of this handoff

This package contains the original datasets supplied by the project owner, generated class-project documents, analysis code, and enough context for another agent/contributor to continue the work without restarting the investigation.

The class project asks for a real-world societal problem where AI/ML is central to the solution and culminates in a functional application. The selected domain is **Colorado orphaned oil and gas wells**.

Two research/solution paths are currently in scope:

1. **Primary / more research-oriented approach:** predict whether an orphaned well is likely to have a future documented environmental or well-integrity concern using only historical information available before the outcome period.
2. **Fallback / simpler supervised-learning approach:** train a model to reproduce Colorado's existing **Low / Medium / High Priority Rank** using orphan-well/site features, thereby automating part of the state's current prioritization workflow.

The project owner is currently leaning on the fallback as a practical option if the future-event target is too difficult to define cleanly.

---

## 2. Current research framing

### Path A — Predict future documented concern

Research question:

> Can machine-learning models use historical well characteristics and inspection history to identify Colorado orphaned oil and gas wells that are more likely to have a documented environmental or well-integrity concern during a future inspection period?

This is a temporal prediction problem. A cutoff date (for example `2023-01-01`) separates inputs from outcomes:

- **X (features):** information known before the cutoff.
- **y (label):** a qualifying environmental/integrity/corrective-action outcome observed after the cutoff.

Important: the exact positive-label rule is **not finalized**. Presence of a record in `Environmental.csv`, `Spills.csv`, or `Bradenheads.csv` does not automatically mean a true adverse condition; the contents/fields must be examined to distinguish an actual concern from routine documentation.

### Path B — Automate Colorado Priority Rank (fallback)

Research question:

> Can a supervised machine-learning model learn to classify Colorado orphaned well/site records into the state's existing Low, Medium, and High Priority Rank categories using measurable well, integrity, environmental, inspection, and geographic features?

This is a **multiclass classification** problem:

- **X:** age / years in service, well status, well type, inspection history, spill history, environmental findings, MIT information, Bradenhead information, geography, and any other defensible features available at the time of ranking.
- **y:** Colorado's staff-assigned `Priority Rank` = `Low`, `Medium`, or `High`.

This approach should be described as **automating or learning part of the existing prioritization workflow**, not replacing regulators or professional judgment.

Critical caution: if Colorado's Priority Rank was itself created from some of these factors, the model is learning the state's historical decision rule. That is acceptable for an automation project, but claims should be limited accordingly. Avoid saying the model independently discovers environmental risk.

---

## 3. Original data files included

Located in `original_inputs/`.

### `US_orphaned_wells_2026.csv`

USGS 2026 United States Documented Orphaned Well Database. This is the actual row-level data file and is the anchor for identifying documented orphan wells.

Useful fields include state, `primary_identifier` (API/other ID), coordinates, well type/status, and other well attributes.

The associated metadata file is `US_orphaned_wells_2026.xml`.

USGS metadata DOI/source:
- https://doi.org/10.5066/P13FHBYG
- https://www.usgs.gov/data/united-states-documented-orphaned-well-database-2026

### `DAD_Export.zip`

Colorado ECMC Daily Activity Dashboard export. Important discovery: a separate "Well Spots" download is **not required** for the current workflow because this ZIP includes `dailyActivityDashboard.xlsx`, whose `Well_Status` worksheet contains well-level data.

Important fields observed in `Well_Status` include:

- API County Code
- API Sequence Number
- Well Name
- Well Number
- Operator / Operator Number
- Section / Township / Range
- Status
- Status_Date
- Facility ID
- Latitude / Longitude
- County
- Well Class

### `MIT.zip`

Contains `MIT.xlsx` and associated metadata. Mechanical Integrity Test data include fields such as:

- ApiCountyCode
- ApiSequenceNumber
- TestDate
- WellTestStatus
- TestType
- LossGain
- pressure-related information

MIT coverage for the Colorado orphan-well cohort is much smaller than inspection coverage, so MIT is currently best viewed as an optional/secondary feature source rather than the sole target source.

### `Inspections_csv.zip`

Contains multiple ECMC inspection-related tables. Important files include:

- `BasicInfo.csv`
- `WellInfo.csv`
- `CorrectiveActions.csv`
- `Environmental.csv`
- `Spills.csv`
- `Bradenheads.csv`
- `Locations.csv`
- `Complaints.csv`
- `WellIdles.csv`
- `WellDrills.csv`
- `WellNameStatuses.csv`
- additional inspection child tables

`WellInfo.csv` provides the bridge between an API/well and an inspection document number (`DocNum`). Child tables can then be joined through `DocNum`.

### USPTO pasted-search files

The two `Pasted text(...)` files are unrelated to the ML analysis; they document prior trademark-search work for a possible business name, **Perdura Technologies, LLC**. They are included because they were supplied by the user and requested as part of the handoff package.

---

## 4. Data relationships discovered

### A. API normalization

USGS Colorado identifiers are commonly represented with more digits than needed for the basic Colorado well key. The feasibility script normalizes USGS identifiers to the first 10 digits.

ECMC stores API components separately. The working normalized key is:

```text
05 + 3-digit County Code + 5-digit Sequence Number
```

Example:

```text
State:    05
County:   001
Sequence: 06072
API10:    0500106072
```

This normalized `api10` key is used to join USGS, ECMC Well_Status, inspection `WellInfo`, and MIT data.

### B. Inspection joins

`WellInfo.csv` contains:

```text
API fields <-> DocNum
```

Then `DocNum` links a well to inspection child tables:

```text
API
  -> WellInfo.csv
      -> DocNum
          -> CorrectiveActions.csv
          -> Environmental.csv
          -> Spills.csv
          -> Bradenheads.csv
          -> other inspection tables
```

---

## 5. Feasibility results already obtained

Using the included `orphan_well_feasibility.py` script and the supplied files, the analysis produced approximately the following results:

| Check | Result |
|---|---:|
| Colorado orphan wells in USGS | **1,302** |
| Matched to ECMC `Well_Status` | **1,302 (100%)** |
| Orphan wells with inspection history | **1,269 (97.5%)** |
| Inspection-related well records | **7,748** |
| Unique inspection documents | **7,232** |
| Orphan wells with MIT history | **149 (11.4%)** |
| MIT records for orphan wells | **429** |
| Wells appearing in corrective-action records | **960 (73.7%)** |
| Wells appearing in environmental records | **85 (6.5%)** |
| Wells appearing in spill records | **171 (13.1%)** |
| Wells appearing in Bradenhead records | **279 (21.4%)** |

A temporal feasibility test using `2023-01-01` as the cutoff found approximately:

- **1,263** wells with pre-cutoff inspection history.
- **202** eligible wells with a post-cutoff corrective-action event (~16%).
- **164** eligible wells with a post-cutoff composite Environmental/Spill/Bradenhead record (~13%).

These counts show that the data are rich enough for a class ML project, but the future-event label still requires semantic validation.

---

## 6. Important interpretation caveats

1. **Record existence is not the same as an adverse outcome.** A Bradenhead, spill, or environmental record may be routine documentation. Inspect detailed fields/comments before labeling `y=1`.
2. **Inspection frequency can bias outcomes.** Frequently inspected wells may appear "riskier" merely because more observations exist.
3. **Avoid temporal leakage.** If predicting future events, no feature can use information recorded after the prediction cutoff.
4. **Priority Rank automation is label imitation.** If the fallback model uses the same factors Colorado staff already use to assign priority, performance shows how well ML can reproduce the historical ranking—not that it has discovered an independent physical risk mechanism.
5. **Site vs well granularity must be resolved for Priority Rank.** Colorado Priority Rank may be site-level while many ECMC/USGS records are well-level. A clean mapping from Priority Rank site records to API/well records is still required.
6. **Do not claim causation.** Association between a well and an environmental record does not establish that the orphaned well caused contamination.

---

## 7. Missing item for the fallback model

The package does **not yet contain the Colorado staff budget briefing / annual orphan-site priority table as a machine-readable label file**.

The fallback model needs a table containing at minimum:

```text
Location ID / Site identifier
Priority Rank (Low / Medium / High)
Ranking snapshot date / fiscal year
```

Ideally also:

```text
County
Basin
Site status
Number of remaining wells
Operator / former operator
```

The next contributor should obtain the relevant Colorado annual orphaned-site list / staff budget briefing and determine how to join its `Location ID` or site identifier to the well-level records in `DAD_Export.zip` / inspection data.

Possible path:

```text
Priority table (site-level)
    -> Location ID
        -> ECMC site/location tables
            -> Facility ID / API
                -> well-level feature history
```

Do not assume the mapping until verified in the actual files.

---

## 8. Recommended next steps — Priority Rank fallback

1. **Acquire the Priority Rank label table** from the Colorado staff budget briefing / annual orphaned-site list.
2. Parse it into CSV/Excel if necessary, preserving the exact rank and snapshot date.
3. Identify the join path from `Location ID`/site to API/well.
4. Decide modeling unit:
   - Prefer **site-level** if Priority Rank is site-level.
   - Aggregate well-level features to site-level where necessary (count, max, mean, most recent, any-event flags).
5. Build one row per ranked site with only features available at or before the rank snapshot.
6. Inspect class counts for Low / Medium / High.
7. Establish a simple baseline (majority class + multinomial logistic regression).
8. Train candidate models:
   - Decision Tree
   - Random Forest
   - Gradient Boosting / XGBoost (optional)
   - SVM (optional)
9. Evaluate with:
   - confusion matrix
   - per-class precision/recall/F1
   - **macro F1**
   - balanced accuracy
   - weighted F1
10. Add explainability:
   - tree feature importance
   - permutation importance
   - SHAP if time allows
11. Build Streamlit app:
   - select/site search
   - Low/Medium/High predicted priority
   - confidence/probabilities
   - top factors influencing prediction
   - map and historical context
12. State clearly that final prioritization remains a human/regulatory decision.

Because the classes are ordered (Low < Medium < High), ordinal methods could be explored later, but a standard multiclass classifier is simpler and sufficient for the course.

---

## 9. Recommended next steps — Future-event path

If the team chooses the more research-oriented prediction instead:

1. Inspect `CorrectiveActions.csv`, `Environmental.csv`, `Spills.csv`, `Bradenheads.csv`, and MIT fields in detail.
2. Define a reproducible `y=1` rule for a genuine environmental/integrity concern.
3. Choose a cutoff date and prediction window.
4. Aggregate pre-cutoff features per well:
   - inspection count
   - prior corrective-action count
   - prior qualifying spills
   - prior environmental findings
   - Bradenhead history
   - time since last inspection
   - well status / status duration
   - well type/class
   - MIT features where available
   - location/geography
5. Split temporally, not randomly, where possible.
6. Compare Logistic Regression, Decision Tree, Random Forest, Gradient Boosting, optionally SVM.
7. Focus on recall, F1, ROC-AUC, and PR-AUC rather than raw accuracy.

---

## 10. How to run the current analysis

The included script is:

```text
code/orphan_well_feasibility.py
```

Suggested local project layout:

```text
project/
  data/
    US_orphaned_wells_2026.csv
    DAD_Export.zip
    MIT.zip
    Inspections_csv.zip
  output/
  orphan_well_feasibility.py
```

Python environment:

```bash
python -m venv .venv
# macOS/Linux
source .venv/bin/activate
# Windows
# .venv\Scripts\activate

pip install pandas openpyxl
python orphan_well_feasibility.py
```

The script reads ZIP-contained CSV/XLSX files directly and creates normalized API keys.

---

## 11. Generated documents in this package

Located in `generated_documents/`.

- `Orphan_Well_AI_Class_Project_Brief.docx` / PDF — earlier project summary, data-source and implementation overview.
- `AI_Assisted_Orphan_Well_Problem_Statement.docx` / PDF — approximately three-page problem statement for the future-concern prediction approach.
- `Alternative_Priority_Rank_Problem_Statement.docx` / PDF — alternative problem statement focused on Priority Rank automation.
- `Alternative_Problem_Statement_Priority_Ranking.docx` / PDF — another revision of the priority-ranking framing.
- `Priority_Ranking_Problem_Statement_v2.docx` — regenerated version after a download issue.

The wording among the Priority Rank documents may overlap; treat the latest regenerated version as the preferred working copy unless the user specifies otherwise.

---

## 12. Existing Colorado process / positioning

Colorado already uses a staff/regulatory prioritization approach for orphaned sites. Previous research in this project identified factors such as population/urbanization, environmental conditions, years in service, spills/releases, venting/leaking, Bradenhead pressure, mechanical-integrity information, surface equipment, and related site/environmental considerations.

The class project should therefore avoid claiming:

> "We invented a new risk score Colorado does not have."

Better positioning for the fallback:

> "We evaluate whether supervised machine learning can learn and automate the Low/Medium/High prioritization pattern reflected in Colorado's historical orphan-site rankings, while providing consistent, explainable decision support."

Better positioning for Path A:

> "We test whether historical well and inspection data can predict a future documented concern, complementing—not replacing—Colorado's existing rule-based prioritization process."

---

## 13. App concept

Recommended class MVP stack:

- Python
- pandas
- scikit-learn
- Streamlit
- optionally GeoPandas

Potential pages:

1. Overview dashboard
2. Colorado map of orphan wells/sites
3. Well/site detail and history
4. Model prediction + explanation
5. Model performance / methodology
6. Ethics and limitations

Avoid over-scoping into methane sensors, groundwater simulation, cost optimization, and LLMs in the first class version.

---

## 14. Related business direction (not required for the class)

The class project has also been discussed as a possible seed for a commercial infrastructure-intelligence platform. Earlier working names included **Groundstone Technologies**; more recent discussion favored **Perdura Technologies, LLC** because "Perdura" conveys endurance.

A Colorado entity-name search reportedly showed availability, but trademark/common-law clearance remains a separate issue. Existing uses of "Perdura" in technology were found, so no final statement of trademark availability should be made without professional clearance.

The broader commercial vision is decision support for legacy/critical infrastructure: data integration, risk intelligence, cost prediction, portfolio optimization, field workflows, and monitoring.

---

## 15. Suggested handoff message to the next contributor

> Start by running `code/orphan_well_feasibility.py` against the original inputs to reproduce the 1,302-well Colorado cohort and join metrics. Then focus on the Priority Rank fallback: obtain the Colorado annual orphan-site priority table, inspect its identifiers and class counts, and establish a defensible site-to-well mapping. Do not begin model training until the modeling unit (site vs well), label snapshot date, and leakage rules are explicit. If the Priority Rank labels cannot be joined cleanly, return to the future-event path and formally validate the outcome fields in the inspection child tables.

---

## 16. Package notes

Temporary extracted files under `_analysis_tmp/` and page-render PNGs were **not duplicated** into this package because they are reproducible from the supplied ZIP/DOCX/PDF files and would add roughly 580 MB of redundant data. The original source ZIPs and final user-facing artifacts are included.
