**Groundwater sampling priorities near orphaned wells — proposed class project**

Research/design checked October 3, 2026. Proposed decision: help an environmental agency choose where to collect groundwater samples or investigate existing elevated chemistry near orphaned wells. The learned task is predicting a measured constituent at groundwater monitoring locations. Cleanup-benefit estimation and identification of the responsible polluting well require additional evidence beyond this project.

**Question, target and unit of analysis**

Start with chloride concentration, in mg/L, using regression on an appropriate log scale. The earlier audit found more chloride observations than dissolved-methane observations. A second option is total dissolved solids. Chloride can reflect natural geology, road salt, wastewater and energy-production wastes; its presence alone does not identify an orphan-well source. [USGS source assessment](https://www.usgs.gov/publications/methods-evaluating-potential-sources-chloride-surface-waters-and-groundwaters)

An optional classification target is whether an observed sample exceeds 250 mg/L chloride. This is EPA's secondary aesthetic benchmark, not a health-safety cutoff or proof of contamination from oil/gas. The observed concentration supplies a real supervised label even when converted into a threshold. [EPA guidance](https://www.epa.gov/sdwa/secondary-drinking-water-standards-guidance-nuisance-chemicals)

Use water-monitoring stations and dated samples as the training units. Orphan wells are nearby explanatory features. Keep every sample from the same station in one evaluation group. If an observation appears repeatedly because it was associated with multiple orphan wells, represent it once and aggregate the neighboring-well features. Do not treat that repetition as additional labels.

**First deliverable: a recent-data audit**

The [existing USGS prejoined release](https://www.sciencebase.gov/catalog/item/64e79b1ed34eeb681137f4ff) is useful for learning the schema and checking associations. A new local audit deduplicated station/activity identifiers, selected rows with chloride, and restricted station type to the exact value `Well`:

| Sample date begins | Distinct stations | Station/activity rows | Stations with any reported chloride >250 mg/L |
|---|---:|---:|---:|
| 2010 | 516 | 1,002 | 69 |
| 2015 | 334 | 548 | 38 |
| 2020 | 96 | 140 | 12 |
| 2022 | 36 | 49 | 6 |

The release ends in 2023. These are provisional coverage counts, not clean labels: source censoring/qualifier metadata were removed during the publisher's transformation. A station with multiple samples may occur above and below the threshold. The exact station-type restriction is conservative and excludes some legitimate well subtypes. No model has been trained.

The useful next acquisition is regional groundwater results from the [Water Quality Portal](https://www.waterqualitydata.us/beta/), including physical/chemical results, station metadata, detection limits, qualifiers and sampling dates. Use its WQX3 profiles: the older interface does not include newly added or modified USGS observations after March 11, 2024. [USGS migration guidance](https://waterdata.usgs.gov/blog/wqx3/)

Retrieve all suitable groundwater samples in candidate regions, including stations farther from orphan wells. Select the final region based on usable recent stations, spatial coverage and outcome variation. The existing snapshot has the most post-2010 chloride stations in California, but that does not establish California as the best region after updated data and source-quality checks. Count independent locations and spatial groups, not just samples.

**Build the training table**

| Component | Suggested contents |
|---|---|
| Label | Qualified observed chloride concentration, date, units and method/detection metadata |
| Orphan-well predictors | Distance to nearest documented orphan; counts within several radii; types; age/depth if publicly obtainable and correctly aligned in time |
| Groundwater predictors | Station depth, known aquifer, geological context; missingness indicators |
| Other-source context | Public land cover/urban/agricultural indicators and road density where obtainable |
| Planning context | Groundwater use, nearby population, observation age and sampling gaps; separate from the chemical target |

USGS publishes [principal-aquifer GIS data](https://www.usgs.gov/mission-areas/water-resources/science/principal-aquifers-united-states), but the national polygons are coarse representations of uppermost aquifer extents. They are useful context, not proof that two nearby wells share a contaminant pathway. Water-station depth is different from oil/gas-well depth. A surface watershed or downhill direction alone does not establish groundwater-flow direction.

Preserve real dates: current orphan status or current well counts cannot be assumed to describe conditions when a historical water sample was taken. For a first model, choose an explicit recent window and audit inventory source dates against observations. Older samples can help exploratory analysis, but do not silently use them as present-day labels.

At prediction time, use only features available without collecting the target sample. Exclude same-sample conductivity/TDS/chloride-derived quantities from a chloride sampling-priority model unless the product explicitly assumes those measurements are already available. Do not fill missing chemical labels with zero; handle nondetection based on its actual limit and flag.

**Learn and evaluate**

Compare an aquifer/region baseline, a regularized regression, and a tree ensemble. First compare a geology/depth/location model with the same model plus orphan-well features. The project's orphan-well relevance is stronger if those features improve performance in genuinely held-out areas; feature importance alone does not establish causation.

Use spatial holdouts such as separated groups of counties or suitable hydrogeologic regions. Keep stations, overlapping well neighborhoods and duplicated observations together; audit proximity across the train/test boundary. For a future-sample claim, add a temporal holdout. Tune preprocessing/models on the training portion only. Report errors in concentration and on the log scale, spatial performance variation and uncertainty. A classification extension needs enough independent above-threshold locations; use calibration and recall/precision in a held-out sampling shortlist rather than accuracy alone.

**Application and demo**

Provide a regional map showing documented orphan wells and groundwater monitoring locations. Candidate sampling locations should have the station/depth/aquifer information the model needs; avoid presenting arbitrary map points as interchangeable groundwater samples. Display measured versus predicted chemistry, sample age, model support and uncertainty.

Officials can choose a sampling budget and inspect a shortlist with transparent context: elevated predicted chemistry, relevant groundwater use/population, stale observations or gaps. A gap is missing evidence, not a safe-water label. Uncertainty-based exploration can be a separate objective, but its estimates must be checked; evaluating the benefit of an adaptive sampling policy would need new observations or a defensible simulation.

The demo can hide whole groups of known stations, produce a shortlist, and then reveal their held-out measurements to assess enrichment over a baseline. That evaluates detection of elevated chemistry among sampled locations, not all unmonitored locations or the benefit of cleanup. Give the user supporting well lists for investigation without naming a specific well as the proven contaminant source.

**Commitment gate and course fit**

Spend the first two or three days on updated coverage, quality flags, temporal alignment and a basic joined table. Proceed when enough independent locations and spatial groups remain for stable evaluation, usable candidate-location features exist, and simple models can be meaningfully compared. If recent data or held-out performance are inadequate, broaden the groundwater question explicitly or choose the more direct methane/cost project. The [national USGS study](https://www.usgs.gov/publications/a-geospatial-analysis-water-quality-threats-orphan-wells-principal-and-secondary) also cautions that water-quality coverage may not identify oil/gas contamination.

This scope fits the assignment's learned prediction component, deployable application, societal use and evaluation. The project can report that a model predicts observed groundwater chemistry and supports sampling decisions. It should not claim to predict cancer, prove a specific well caused contamination, or estimate water-quality improvements after plugging without a separate causal design.

[Coverage evidence](groundwater_recent_coverage_checks.json) contains aggregates only. This turn added research documentation, installed no dependencies, and made no deployment or external writes. Source-data refresh, feature joins, training, app implementation and field validation remain future work.
