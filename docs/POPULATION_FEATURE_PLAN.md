# Population and next derived features

2026-11-08. User direction: focus on features before further algorithm tuning.
Add a population-related feature and propose additional summarized inputs.

## First addition: county population

`county_population_2025`: July 1,2025 Census population estimate for the county
containing the site's current GIS coordinates. Census released Vintage2025 in
March2026, before our November2026 snapshot. Freeze the file/vintage/retrieval
hash. These revised estimates must not be treated as data available in July2025
or earlier simply because they contain older-year columns.

Source: [Census county estimates](https://www.census.gov/data/datasets/time-series/demo/popest/2020s-counties-total.html).
Join by county FIPS after geographic assignment to the preserved county polygons,
not by county-name spelling or an API/facility number. Require a single consistent
county; retain missing/ambiguous assignments explicitly. Compare with available
well county codes as a diagnostic. The source county total is a contextual
predictor, not the number of residents living beside the site.

Implemented `population_v1`: all2,263 candidate sites, including all2,250 scored
sites, received a geographic county assignment and population value across38
counties.2,161 assignments agree with available unambiguous well county codes;
two disagree and are flagged for review (394656,400864). Geographical assignment
is retained rather than silently replacing it with API county codes. Five new
unit tests plus all existing tests pass; Census bytes, raw counts, foreign keys
and partial-table SQLite integrity were checked. Existing county GeoJSON has64 Polygon/MultiPolygon features
with name/FIPS only. It has no official land-area field, so do not derive a
purported land-population density from those properties or approximate degrees².

## Better local population measures

| Proposed column | Definition | Why add it / source work |
|---|---|---|
| `county_population_density_km2` | County population / official county land area in km² | Cheap improvement over total population; needs official area joined by FIPS |
| `local_population_5km_2020` | Sum of2020 Census block population for internal points within5km | More local than county context; an approximation because residents are represented by block points |
| `population_distance_weighted_5km_2020` | Sum over blocks of `population * exp(-distance_km/5)` within a fixed15km buffer | Smooth proximity feature; recognizes several nearby settlements without arbitrary city-size cutoffs |
| `distance_to_populated_area_km` | Distance to a consistently defined Census urban-area boundary | Human-readable remoteness; needs geographic boundary data, not county centroids |
| `tract_population_density` | ACS tract population / tract land area | More current small-area context, though large rural tracts remain coarse; retain estimate vintage and margin of error |

Earlier recommendation was a local5km population count, followed by a weighted
version. The user subsequently selected exponential **town-based** population
potential as the next planned addition, with5/20km half-weight distances. The
block-based alternatives below remain longer-term ideas. The5km scale is a fixed
initial modeling choice, not a medically validated exposure radius or a knob to
sweep until accuracy rises. Use kilometers/geodesic distances and include nearby
blocks across county/state borders. Population weighting is context, not a
calculation of individual health risk.

Census [2020 block layouts](https://www.census.gov/programs-surveys/geography/technical-documentation/complete-technical-documentation/tiger-geo-line.2020.html)
provide population counts and internal-point coordinates for this construction.
The Census [2024 ACS population table](https://data.census.gov/table/ACSDT5Y2024.B01003?d=ACS+5-Year+Estimates+Detailed+Tables)
is a more recent alternative for tract aggregates. No local-radius population
feature has been computed yet. A county-center distance is not a substitute:
county geographic centers can be uninhabited, and whole counties are too large
to place all residents at one point.

## More derived columns, prioritized

The prior development experiment already added total wells, maximum depth,
median age/elevation, PA/SI/PR status fractions, status-update age, basin and
recorded action/spill counts. Those are not new proposals. Useful additions are:

| Proposed column | Construction | Current availability / checks |
|---|---|---|
| `fraction_wells_remaining` | Remaining / source total wells when total>0 and counts consistent | Existing site snapshots; total0→unknown/not applicable, not division by zero |
| `well_age_range_years` | Oldest minus youngest valid linked-well age | Existing GIS; single observed well→0; preserve observed/missing-well counts |
| `measured_depth_range_ft` | Maximum minus minimum positive linked-well depth | Existing GIS; describes within-site heterogeneity; audit units/invalid values |
| `days_since_recorded_corrective_action` | Cutoff minus latest eligible action-bearing event | Existing inspection children, distinct documents; does not imply action is unresolved |
| `action_documents_fraction_3y` | Action-bearing inspection documents / all eligible inspected documents in window | Existing records; zero denominator→NULL; consistency requires same window and site attribution |
| `latest_stormwater_bmp_code` plus `observation_age_days` | Last coherent dated BMP assessment, category retained | Existing raw inspection fields; verify code definitions and same-date conflicts; no universal P/I/F→severity assumption |
| `max_recent_bradenhead_pressure_psi` | Vetted recent pressure observation over linked wells | Engineering relevance; units, event/receipt dates, inspection type and sparse coverage need validation |
| `distance_to_surface_water_km` | Site point to nearest mapped surface-water feature | Requires an official hydrology layer; valid point/line geometry and projection checks |

Start with **county population**, then **fraction remaining**, **age/depth ranges**
and **action recency**: readable and small. Add a local population measure as the
first new spatial source. Engineering/environmental features may be more closely
related to official scoring but require more semantic work.

## Layers and verification

Persist downloaded Census bytes/manifest and complete source rows in `raw_*`;
normalize county FIPS/vintage/population in `harm_county_population`; store the
site-level addition separately as `ml_population_features` with provenance and
quality flags. Preserve frozen latest_v1 and its trained artifacts until a
versioned candidate dataset is validated and compared on development folds.

Check64 distinct Colorado county estimates; valid integer nonnegative counts;
coordinate/Polygon/MultiPolygon/holes/boundary handling; one row per site;
county-FIPS join coverage; source-well county disagreements; and unchanged
original model artifact hashes. New inputs must not depend on official scores,
labels or test membership. No model retuning or fresh final-test claim is part
of this feature-addition pass. Compare population additions using paired
stored development folds, with geographic sensitivity checks before claiming
performance on new regions.

## Follow-up: town-based population potential

User proposed population/distance to each town, then asked about polynomial or
other standard weighting. Colorado Municipal League's2026 material reports273
incorporated municipalities (cities/towns); Census-designated unincorporated
places should also be considered.2,250 ×273 =614,250 point-pair distances, a
small computation. Prefer a few aggregate proximity columns over273 town-specific
columns that can encode site geography and overfit. Use a consistent place
inventory/year and avoid overlapping metro totals plus their component cities.

Standard population-potential/gravity construction is `sum(population_j * f(d_j))`.
Inverse-power, negative-exponential and Gaussian decays are common in spatial
accessibility; see [government methodology](https://dsd-esdc-edsc.github.io/pass/)
and [original spatial-accessibility study](https://pmc.ncbi.nlm.nih.gov/articles/PMC3022635/).
This is a mathematical analogy for a predictive context feature, not a calibrated
pollution-transport model. Original P/d is already nonlinear in distance.

User-approved planned town-based features (not implemented): `sum(P_j * 2**(-d_j/h))`, an exponential
with fixed half-weight distance h, initially5km and optionally a separate20km
context column. At h, weight=.5; at2h, .25. No division-by-zero behavior,
monotone nonnegative weights, and remote cities contribute little at small h.
Units are weighted-person index, not people/km or literal exposed residents.
An inverse-power alternative is `sum(P_j/(1+d_j/h)**p)` with fixed p=1or2.
An arbitrary unconstrained polynomial can become negative or rise at distance;
use a standard decay rather than fit such a polynomial. Select at most a few
predeclared scales using development data; do not chase the original test score.

Town centers place all population at a representative point; city edges,
unincorporated residents and state-border towns require attention. Census blocks
remain a more spatially faithful later source. No town-population source or
distance feature has yet been ingested/computed.

Submission freeze: no additional population implementation/training is required
for this snapshot. See [SUBMISSION.md](../SUBMISSION.md) and [FEATURES.md](../FEATURES.md).
