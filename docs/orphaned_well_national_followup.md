**National orphaned-well project: outcome-data follow-up**

Research checked October 3, 2026. The earlier assessment inspected the national inventory and a thin DOI plugging spreadsheet, but did not exhaust the national outcome sources. A deeper audit found a substantially richer public DOI dashboard dataset. This improves the case for keeping the project: reported intervention costs and pre/post methane values exist at useful scale. Their reporting definitions and independence still need a data gate before committing to a physical-risk model.

The national inventory is a join backbone. It does not need to contain its own targets. A geographically broad application can also use a model validated in a narrower region, provided it clearly identifies where predictions are supported. Nationally compiled data are distinct from data limited to federal lands.

**October 4 clarification: model inputs remain unresolved.** The live USGS inventory and DOI dashboard schemas were rechecked. Neither includes standardized drilling/spud dates, depth, construction/integrity history or production history. `data_file_date` is a source-data date, and DOI's witness date is a plugging date; neither establishes well age. The prior roughly 4,800 matched well identities connect an inventory to candidate outcomes, not to a validated, sufficiently informative training feature table. With only location and type, a model may primarily reproduce regional/type averages or reporting patterns. Its ability to distinguish individual high emitters has not been demonstrated. Distance to communities or water supplies can support planning context but does not itself supply an emissions mechanism.

The nationwide methane option therefore remains conditional on a successful state engineering-data join and label-quality audit. A smaller alternative is the verified Louisiana research table, with 132 distinct wells and drilling/last-production dates, depth, product type and measured methane flow already together. That supports testing a regional regression/ranking baseline without a nationwide engineering join; it does not establish predictive signal or national transfer. The [original USGS inventory analysis](https://pubs.usgs.gov/publication/dr1167/full) used proprietary IHS Markit completion/depth attributes for its age/depth figures, explicitly excluding those attributes from the public release. The missing-feature gate also applies to a cost model trained on the same federal sources.

**Inventory access and identifiers**

The [2026 USGS release](https://www.usgs.gov/data/united-states-documented-orphaned-well-database-2026), published September 30, supersedes the 2022 release and contains 130,121 documented unplugged wells in 28 states. This is a national compilation, not complete coverage of every state or every undocumented well. Its land-rights attribution is a spatial estimate, not an official responsibility determination.

The full 2022 CSV was downloaded and parsed: 117,672 rows, 110,976 API identifiers, and 6,696 other identifiers. The new ScienceBase CSV links returned HTML rather than CSV in this environment. However, the official [USGS API](https://energy.usgs.gov/dowdb/api-doc/) successfully returned all 130,121 records for an identifier/type/status subset, with a matching total in its response header. The 32-field schema was also verified through a small record request. No standardized methane, cost, drilling-age, or depth fields appear in that schema.

In the 2026 API subset, 107,891 records identify their primary identifier as API. Kentucky uses permit identifiers for 15,638 records, Indiana uses 946 IGS identifiers, and other records use Illinois references or unspecified identifier types. Do not assume that national or state datasets all share the same key. Preserve leading zeros, distinguish 10-digit well identities from 12/14-digit variants, and verify ambiguous matches using location and agency records.

For training on completed cleanup jobs, the older inventory is useful as a historical candidate cohort. The newer inventory represents a different population with different source dates. Neither inventory disappearance nor absence from a funding dashboard establishes plugging or a negative environmental outcome.

**New discovery: richer DOI outcome fields**

The [DOI Maps & Data page](https://www.doi.gov/orphanedwells/maps-data) links both a simple spreadsheet and a [Federal, Tribal and State dashboard](https://doildt.maps.arcgis.com/apps/dashboards/eb850e062bb8464895338b0298773984). The dashboard's [public feature layer](https://services.arcgis.com/4OV0eRKiLAYkbH2J/arcgis/rest/services/DOI_BIL_Orphaned_Wells_Web_Map_Joined/FeatureServer/0) exposes richer attributes. Actual selected attributes were downloaded and counted; only aggregate evidence is saved in the repository.

| Actual audit quantity | Count |
|---|---:|
| Completed-work reporting rows | 13,108 |
| State / Federal / Tribal program rows | 12,658 / 338 / 112 |
| Positive reported cost, USD | 12,018 |
| Pre-plugging methane value, g/hour, nonnull | 8,499 |
| Positive pre-plugging methane value | 573 |
| Pre/post methane both nonnull | 8,252 |
| Positive pre value with a post value | 482 |
| Pre value with a non-placeholder method description | 2,419 |

The last count is a screening heuristic, not a verified measurement count. The extraction includes ID, state/county, program/recipient, well type, witness date, reported cost, methane method and pre/post rates. It does not provide drilling age, depth, populated formation, cost provenance, or project grouping. Some rows represent facilities or remediation rather than a single plugged well.

The [official May 2026 reporting template](https://www.doi.gov/sites/default/files/data/owpo-data-reporting-template00120260504.xlsx) permits costs based on invoices, estimates, averages across wells, or other methods. Costs can include plugging, remediation and reclamation with varying scope and overhead. Methane can be measured or estimated; NP, NR and ND mean not performed, not reported and not detected. The dashboard omits important provenance/flag distinctions.

Our audit found that all 5,040 rows with an N/A methane method have pre values of zero. Other method descriptions include concentration-screening instruments and calculated values. A model could learn reporting practices rather than physical emissions if all numeric zeros were treated as clean negatives. Repeated costs likewise need investigation: Kansas has 2,569 positive-cost rows but only 56 distinct values. This is consistent with allocation or recurring prices, although that explanation has not been verified. The dataset is a candidate source, not 13,108 independently validated physical outcomes.

**Actual provisional join to the national inventory**

After trimming and uppercasing state codes, using state plus the first ten digits of API identifiers, the 2022 inventory matched **4,852 dashboard rows** representing **4,831 distinct state/API10 identities**. There was no fuzzy or spatial matching; malformed 13-digit identifiers were excluded rather than repaired. Within this provisional overlap:

| Available candidate label | Rows |
|---|---:|
| Positive reported cost | 4,234 |
| Pre methane nonnull | 2,685 |
| Positive pre methane | 322 |
| Pre methane with a non-placeholder method description | 1,316 |
| Pre/post methane both nonnull | 2,593 |

These are row counts before label-quality filtering and final deduplication. Nine matched rows have multiple inventory candidates after API suffixes are collapsed. Raw IDs also repeat in the dashboard. The join has not been verified against coordinates, source dates or agency crosswalks. A method description does not certify flow quantification, and nonnull pre/post values do not certify comparable measurements. Nonetheless, this is concrete evidence of a potentially useful historical national training cohort, rather than an assumption based on website headings.

All dashboard records describe completed interventions. Selection for funding, accessibility, contractor practices and agency reporting can differ from the remaining unplugged population. Cost predictions need a consistent scope, and emissions predictions need credible measurements and external validation. Post-plugging failure classification looks weak: only 19 rows report positive post methane. Paired measurements can describe changes at treated wells; they do not establish community-health improvement or an unbiased intervention effect.

**Groundwater: a second national angle with different limits**

The [USGS groundwater release](https://www.sciencebase.gov/catalog/item/64e79b1ed34eeb681137f4ff) already associates monitoring observations with the 2022 inventory. Actual CSVs, dictionary and transformation code were parsed.

| Audit quantity | Count |
|---|---:|
| Orphan-well identifiers with associated observations | 19,707 |
| Water-monitoring stations | 8,585 |
| Raw well–station/activity association rows | 80,283 |
| Stations with dissolved-methane observations | 221 |
| Stations with chloride observations | 7,355 |
| Stations with TDS observations | 5,537 |
| Stations associated with more than one orphan well | 4,524 |

Repeated associations are not new independent outcomes: a single station can be associated with hundreds of wells. The dissolved-methane averages attached to 901 orphan wells originate from only 221 monitoring stations. Methane here is dissolved concentration in mg/L, not atmospheric emissions in g/hour.

Many measurements are historical: the median chloride station-day is in 1987; only 1,007 chloride station-days are from 2010 onward. Published transformations discard detection/qualifier/limit fields, which should be recovered from source observations. Station types also require filtering. `OW_Rec_no` is the original inventory row number, not a stable ID; use `USGS_OW_ID` and verify state/location when updating the crosswalk.

A defensible target is measured groundwater chemistry, such as log chloride or TDS, at a monitoring station. Evaluate whether nearby orphan-well features improve predictions beyond geology, aquifer/depth and location. Keep connected stations/wells and spatial clusters together in evaluation. Nearby elevated chemistry does not label a particular orphan well as the cause. The [2025 USGS paper](https://www.usgs.gov/publications/a-geospatial-analysis-water-quality-threats-orphan-wells-principal-and-secondary) similarly warns that national water-quality coverage is sparse and may not identify contamination from oil/gas development.

This angle could become **prioritizing groundwater sampling or investigation**, rather than estimating cleanup benefit. For sparse or unmonitored areas, distinguish uncertainty and data need from predicted contamination. Lack of a nearby observation is missing data, not a clean-water label.

The subsequent [groundwater project outline](research/early-exploration/groundwater_project_outline.md) develops the target, station-level training table, updated-data acquisition, validation and sampling app. Its additional date-filtered coverage audit confirms that recent observations are a key commitment gate.

**Regional methane studies are still useful**

The earlier Louisiana release remains the strongest verified compact feature-rich study: 132 wells with measured flow, drilling/production dates and depth. Additional actual downloads include [California's 121-well study](https://acs.figshare.com/articles/journal_contribution/13169565) and [Oklahoma's 179-row methane table](https://data.mendeley.com/datasets/nvdrt2yk3n/1). However, California lacks API/coordinates/explicit IDs in the export; Oklahoma has only simplified IDs, status and methane/ethane, including an exact duplicate. The California population is mostly plugged wells; it is not a broad sample of unplugged orphans. Harmonizing units alone does not resolve population, method or detection-limit differences.

These studies support regional baselines and robustness investigations. They do not automatically combine into a nationwide, join-ready labeled population. A purported national emissions inventory using assigned emission factors would also be a model-derived target, rather than an independent physical measurement.

**Recommended project options and commitment gate**

1. **Emissions-informed inspection prioritization.** First audit the DOI pre-plugging labels, method definitions and state well-record joins. Predict a verified quantitative flow target or meaningful high-emitter threshold from features available before field measurement. Add nearby population/water/ecosystem context transparently. Evaluate spatial/recipient holdouts and emissions captured in a held-out top-k inspection shortlist, comparing simple baselines. Display uncertainty and restrict predictions to supported populations.
2. **Cleanup budget planning.** Audit cost provenance and define a comparable intervention scope in selected states. Predict reported cost with intervals and compare against state/well-type baselines. Recover drilling/depth and project grouping where public. Split related projects and duplicate wells together. Only label the target actual paid cost when invoices and scope support that definition.
3. **Groundwater sampling priorities.** Build a station-level chemistry model and identify where additional sampling would be most useful. Use recent, appropriately qualified observations and spatial validation. This is a monitoring decision, not attribution of pollution to a well.

For a two-day feasibility spike, select two or three states with interpretable reporting, resolve a sample of IDs and labels, obtain pre-cleanup engineering predictors, deduplicate wells/projects/stations, and fit a simple baseline under a meaningful holdout. The useful denominator is independent, credible labeled sites with usable predictors, not the inventory total. Commit to the surviving target and supported geography; expand only after the validation supports it.

The course's core-ML requirement is met by a learned and evaluated prediction component, while the application can present separate planning objectives. Cancer/farm outcomes are unnecessary for these scopes. A claim that plugging improves health or water quality requires a separate temporal comparison and causal design. No models, performance estimates or causal analyses have been run in this research.

[Aggregate access and join evidence](orphaned_well_national_access_checks.json) records what was retrieved and which checks remain provisional. No dependencies were installed, no raw records or personal/contact data were saved in the repository, and no external service was modified.
