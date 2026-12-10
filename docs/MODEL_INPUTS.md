# Model inputs

The current model, in `artifacts/model/`, uses 22 inputs for each site. All are computed
from the November 8, 2026 snapshot. A missing value stays missing: the model is told it is
missing and is never given a zero in its place.

The official priority score and category are never inputs. Neither are site identifiers,
names or operators.

## Baseline inputs (8)

| Input | Unit | Source | How it is computed |
| --- | --- | --- | --- |
| `remaining_wells` | count | harm_site_snapshots.remaining_wells | Source site count; invalid values NULL |
| `linked_well_count` | count | harm_well_observations current GIS | Distinct unambiguously attributed API10; no matching evidence NULL |
| `oldest_well_age` | years | current GIS spud_date | Maximum valid age; days/365.25 |
| `median_measured_depth` | feet | current GIS measured_depth / Max_MD | Median per unique API; conflicting values NULL |
| `median_vertical_depth` | feet | current GIS vertical_depth / Max_TVD | Median per unique API; paired TVD>MD NULL |
| `inspection_recency_days` | days | harm_inspections inspection_date and direct location_id | Cutoff minus latest eligible date; no known history NULL |
| `recent_inspection_count` | count | harm_inspections inspection_id and direct location_id | Distinct documents in 3-year window; zero only with older known history, otherwise NULL |
| `predominant_well_class` | categorical | current GIS well_class | Mode of unique APIs; ties Mixed |

## Added for the 19-input model (11)

| Input | Unit | Source | How it is computed |
| --- | --- | --- | --- |
| `source_total_wells` | count | harm_site_snapshots.total_wells | Source site count as published |
| `max_measured_depth` | feet | current GIS measured_depth | Maximum across APIs; positive values only; conflicting values per API dropped |
| `median_well_age` | years | current GIS spud_date | Median across APIs of days/365.25 to the cutoff; future dates dropped |
| `median_ground_elevation` | feet | current GIS ground_elevation | Median across APIs; positive values only |
| `corrective_action_documents_3y` | documents | harm_inspection_children correctiveactions | Distinct inspections with a nonblank action dated in the three years to the cutoff; NULL without known inspection history |
| `spill_documents_all_history` | documents | harm_inspection_children spills | Distinct inspections with a spill record up to the cutoff; NULL without known inspection history |
| `fraction_status_PA` | fraction | current GIS well_status | Share of APIs with one unambiguous status equal to PA |
| `fraction_status_SI` | fraction | current GIS well_status | Share of APIs with one unambiguous status equal to SI |
| `fraction_status_PR` | fraction | current GIS well_status | Share of APIs with one unambiguous status equal to PR |
| `median_status_age_days` | days | current GIS status_date | Median across APIs of days from the status date to the cutoff; future dates dropped |
| `basin` | categorical | harm_site_snapshots.basin | Source site value |

## Added for the current model (3)

| Input | Unit | Source | How it is computed |
| --- | --- | --- | --- |
| `distance_to_nearest_place_km` | km | 2020 Census places and the program site file | Great-circle km to the nearest 2020 Census place with any residents. |
| `distance_to_nearest_city_km` | km | 2020 Census places and the program site file | Great-circle km to the nearest 2020 Census place with at least 10,000 residents. |
| `surface_ownership` | categorical | Program site file | Surface owner in the program site file. NULL when a site has conflicting values. |

## Where the code is

| Inputs | Code |
| --- | --- |
| The eight baseline inputs | `training/build_ml_dataset.py`, stored in the `ml_features` table |
| The 11 added for the 19-input model | `derive()` in `training/features_v2.py` |
| Town distance and surface ownership | `training/features_context.py` |
| The ordered 22-input list | `training/features_v3.py` |

`training/inference.py --prepare` computes the derived inputs for a freshly built database.

## Inputs that were tried and left out

Town population potential, county population, inspection equipment flags, days since the
last corrective action, inspection findings, community context, tank battery, fraction of
wells remaining and years on the official list were all built and compared. The reasons
each was left out are in the [improvement research](research/MODEL_IMPROVEMENT.md).
