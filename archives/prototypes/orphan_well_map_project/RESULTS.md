# Orphan Well Project: Priority Rank model and map (Nov 7, 2026)

## What was built

| Piece | File |
|---|---|
| Label table: Colorado OWP Annual Site List (JBC FY2026-27 briefing, Table 4, as of **July 1, 2025**) | `data/sites_labels.csv` (1,897 sites) |
| Site-level modeling table (features dated before July 1, 2025) | `output/site_model_table.csv` |
| Well-level features for the 1,302 USGS Colorado orphan wells | `output/wells_features.csv` |
| Model metrics, out-of-fold predictions, importance, tree rules | `output/model_results.json`, `site_predictions.csv`, `permutation_importance.csv`, `decision_tree_rules.txt`, `grouped_cv_results.json` |
| Interactive map (self-contained HTML) | `output/orphan_well_map.html` · published: https://claude.ai/artifact/HVWvknFEEueKJVBQ2U2SP2 |
| Streamlit shell (map, metrics, site lookup, limitations) | `code/streamlit_app.py` |

Pipeline:
`parse_priority_table.py` → `build_features.py` → `build_site_dataset.py` → `train_models.py` → `grouped_cv_check.py` → `make_map_data.py` → `build_map.py`

## Labels

- Parsed all 1,897 rows of Table 4. The totals match the briefing text exactly: 1,897 sites and 948 unplugged wells.
- Classes: **Medium 816, Low 742, High 339**.
- **Verified join:** Table 4 `Location ID` = ECMC inspection `BasicInfo.LocationId`. From there, inspection `DocNum` links to the child tables, and `WellInfo` links to API, then to Well_Status and MIT.
- 1,632 of the 1,897 ranked sites (86%) have ECMC inspection records before the snapshot. Those sites are the modeling set.
- 857 ranked sites contain wells from the USGS 2026 orphan cohort. Many other ranked sites have no wells left to plug, because their remaining work is reclamation or equipment removal.

## Features (57)

Each site gets:

- **Inspections:** counts, years since last and first inspection, and inspections in the last 3 years.
- **Inspection child tables:** document counts for corrective actions (plus the top 8 types), environmental, spill, Bradenhead, stormwater, tank/berm, pit, complaint, idle-well, reclamation and location entries.
- **Keyword counts from inspector comments:** leak, vent, bubbling, odor, stain, pressure, equipment, stormwater, weeds, wildlife/livestock.
- **Wells at the site:** counts by status and class, years in status, MIT tests, maximum loss/gain.
- **Location:** lat/lon, basin, whether the site is inside a municipality, and **km to the nearest major Colorado city** (an urbanization proxy).
- **From Table 4:** remaining wells to plug.

**Leakage guards:**

- Every dated record must be dated before July 1, 2025.
- A well whose status changed on or after the cutoff is masked.
- OWP `site_status` (Planned / In Progress) is **excluded**, since it may follow from the rank. Operator and county are also excluded.

## Results (repeated stratified 5-fold CV, 3 repeats)

| Model | Macro F1 | Balanced acc. | Accuracy |
|---|---|---|---|
| Majority class | 0.201 | 0.333 | 0.433 |
| Multinomial logistic regression | 0.665 | 0.688 | 0.677 |
| Decision tree (depth 5) | 0.642 | 0.663 | 0.652 |
| **Random forest** | **0.708** | **0.706** | **0.724** |
| Gradient boosting | 0.704 | 0.706 | 0.722 |

Random forest, out-of-fold confusion matrix (rows are the staff rank, columns the prediction):

|  | pred Low | pred Medium | pred High |
|---|---|---|---|
| **Low** (614) | 486 | 112 | 16 |
| **Medium** (706) | 89 | 509 | 108 |
| **High** (312) | **4** | 115 | 193 |

- Per-class F1: Low 0.82, Medium 0.71, High 0.61.
- The most consequential error, a staff-High site predicted Low, happens for only **4 of 312** High sites.

**Robustness checks:**

- **USGS orphan-cohort subset only (n=856):** best macro F1 is 0.665 (gradient boosting). There are only 56 High sites here, so the error bars are wide.
- **Without the well-count features** (remaining wells, wells seen): macro F1 is 0.706, so the result does not hinge on them.
- **Grouped by former operator** (the test sites' operators never appear in training): macro F1 drops to **about 0.55** (random forest 0.549, gradient boosting 0.548, logistic regression 0.508). Sites from one orphaned operator tend to be ranked together and share characteristics, so random CV is optimistic for a *newly* orphaned operator. **Report both numbers.** Even 0.55 is well above the 0.20 baseline.

**What drives predictions** (permutation importance; consistent with Colorado's stated factors):

1. Distance to the nearest city. Median: High 35 km, Medium 65 km, Low 202 km. This matches the "population density and urbanization" factor.
2. Number of plugged/abandoned wells at the site.
3. Remaining wells to plug.
4. Latitude.
5. Years in status.
6. Tank/berm inspection entries.
7. Idle-well entries.
8. Longitude.
9. Years since last inspection.

## Caveats for the write-up

- The model learns Colorado's historical staff ranking. It does not independently measure environmental risk.
- Inspection counts may partly reflect *reverse* causality: High-priority sites may get inspected more often because they are High.
- Geography is a strong signal. Part of it is a genuine factor (urbanization), and part may be an operator- or batch-level proxy. The grouped-CV result quantifies this.
- Staff use site visits, photos, landowner issues and judgment, none of which is in public data.
- About 14% of ranked sites (265) have no ECMC inspection records and could not be modeled.

## Map

- **Two layers:**
  - Ranked OWP sites (1,596 with coordinates)
  - USGS orphan wells (1,302)
- **Color modes:** staff Priority Rank, model prediction, model vs. staff (agree / model lower / model higher), integrity/environmental record, years since last inspection; on the wells layer, also ECMC status and well class.
- **Interaction:** county filter (also by clicking a county), search, a detail panel with model probabilities and inspection history, a table view, and dark mode.
- **Basemap:** county outlines instead of web tiles, because the artifact host blocks external tiles. In Streamlit, swap in folium/pydeck tiles if you want streets.

## Update: clustering and new-site upload

- **Clustering:** dense points group into bubbles when zoomed out. Each bubble shows its count in the middle, and its ring shows the category mix for the current "Color by" setting. Bubbles split as you zoom in, and the map shows individual points from zoom 12 on. A "Group nearby points" checkbox turns grouping off.
- **Upload new site (JSON):** scores one or more new sites in the browser with a compact 80-tree random forest (`code/export_browser_model.py` → `output/browser_model.json`; CV macro F1 0.70, versus 0.71 for the full model). The browser scorer matches Python to within 0.005 probability on 40 test sites.
  - **Format:** a JSON object, or an array of objects. `lat`/`lon` are required, plus `location_id` or `name`. Field names match `site_model_table.csv`. Missing counts default to 0, missing continuous fields default to the training median, and distance to the nearest city is computed from lat/lon.
  - **Example:** `data/example_new_site.json`.
  - **Display:** uploaded sites appear with a dark ring, are never grouped into bubbles, and show the prediction, the class probabilities, and how many of the inputs were provided.

## Update: search by Location ID, operator, or API

- The search box suggests matches as you type, under a "Search by" selector (Any / Location ID / Operator / API).
  - **Location ID:** the ECMC site ID from Table 4, e.g. `311791`.
  - **API:** any well at the site. Accepted forms are `05-103-06072`, `0510306072`, the 14-digit USGS form, or county-sequence `103-06072`. Site-to-API links come from ECMC inspections (`code/site_apis.py` → `output/site_apis.csv`, 1,767 site–API pairs). These are used for search only, not as a model feature.
  - **Operator:** matches by name or operator number. Choosing one filters the map to that operator's sites and lists them with staff rank vs. model rank. "Show all" clears the filter.
- The detail panel and table view show each site's well APIs.

## Update: OWP work status and work type (FY2024-25)

- Parsed Table 1 of the JBC briefing (`code/parse_work_table.py` → `data/site_work_fy25.csv`): 687 task records covering 621 sites. Each record has its work codes (PLUG, DCOM, OFFL, RECL, EREM, ESAM, OTHR), task status, project and work comments. One project-wide row (Omimex, OTHR, field inspections) has no site ID and is skipped.
- 597 of the 1,897 Table 4 sites have FY2024-25 work. Every site marked "Planned" in Table 4 has no FY25 task, so the two tables agree.
- **New map views:** "OWP work status" (work in FY25 / FY25 tasks completed / in progress with no FY25 task / planned) and "FY2024-25 work type" (plugging / equipment and flowline removal / reclamation, remediation, sampling).
- **Other additions:** a "Work" filter, a per-site work panel with task status and comments, and work columns in the table view.
- Work status is **not** a model input. It may follow from the rank, the same reason site_status was excluded.

## Review of Orphan_Well_Explorer_app (other session)

- **Strengths:** a Streamlit app with a street-map background; joins wells to sites through the USGS `secondary_identifier` (`OWPSite:<id>`); a site panel listing wells with ECMC links, the last MIT result and recent inspection notes; filters for field and "only sites with" records; decision-support guardrails.
- **Key gap:** its universe is the 1,281 USGS orphan-well sites. Only 886 of those are in the July 2025 ranked list, and the map **misses 1,011 ranked sites, including 277 of the 339 High sites** (mostly sites whose wells are already plugged and that are now in reclamation or remediation). The 395 USGS sites not in the July 2025 list are candidates for model scoring as "not yet ranked".
