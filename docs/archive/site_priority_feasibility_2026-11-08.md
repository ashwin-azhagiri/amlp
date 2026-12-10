# Colorado site-priority feasibility: target-led reassessment

Research date: 2026-11-08. No classifier was trained or evaluated. This report
assesses labels, row grain, feature availability, historical reconstruction and
the remaining evidence needed before implementation.

## Assessment

The project has a credible data foundation for studying **official site-priority
classification**, substantially richer than the teammate explorer alone. Two
official target snapshots are now extracted locally, with dated inspection and
MIT coverage and potential physical well attributes linked at site grain.

Proceed with the data-definition research gate. Do not call the availability
matrix training-ready: current GIS attributes are retrospective, historical
version/receipt evidence is incomplete, site associations have exceptions, and
condition/revision semantics need validation. No evidence yet shows predictive
performance, staff-time savings or independent environmental-risk measurement.

The most important scope decision is whether the product addresses all orphaned
sites requiring program attention or only sites with wells left to plug. The
official target includes both; the explorer largely represents the latter.

## 1. Official targets and exact grain

The [FY2026–27 briefing](https://content.leg.colorado.gov/sites/default/files/fy2026-27_natbrf2.pdf)
was published **December 2, 2025**. Appendix Table 4, PDF pages **80–108**,
is the annual orphaned-site list **as of July 1, 2025**. The fiscal-year name is
not the feature cutoff date. The accompanying report explicitly excludes
federal/tribal surface or mineral jurisdiction from this list.

The [FY2022–23 briefing](https://content.leg.colorado.gov/sites/default/files/images/jbc_staff_budget_briefing_fy2022-23_natural_resources_2.pdf),
published **November 16, 2021**, includes the **July 1, 2021** priority list
on PDF pages **72–79**. Its narrative on PDF page 49 identifies the snapshot.

| Snapshot | Unique Location IDs | Low | Medium | High | Sites with remaining wells | Remaining-well sum |
|---|---:|---:|---:|---:|---:|---:|
| 2025-07-01 | 1,897 | 742 | 816 | 339 | 933 | 948 |
| 2021-07-01 | 547 | 94 | 331 | 122 | 233 | 236 |

Both extractions passed contiguous source-count, unique Location ID, class and
remaining-well narrative-total checks. Two 2021 rows have a blank Basin in the
source; this missingness is preserved. The target CSVs retain source page, row
text, operator text, county, basin, site status and remaining-well count for audit.
Presence in the label source does not automatically make every column a predictor.

**Model row key: `(location_id, rank_snapshot_date)`.** For one snapshot this is
one row per site. Wells are children; inspections are documents/events; OWP GIS
geometry/status rows must be grouped by `(TypeID, SiteID)`. A numeric SiteID for
a pit, spill or pipeline must not be interpreted as a Location ID.

```mermaid
flowchart LR
    T["Target: Location ID + ranking date + Priority Rank"] -->|"same Location ID; earlier dates"| I["Historical inspection documents"]
    I -->|DocNum| C["Dated condition and action records"]
    I -->|"WellInfo API10"| W["Historically associated wells"]
    W -->|"API10; temporal caveat"| G["Current GIS spud/depth attributes"]
    W -->|"test/report and availability dates"| M["MIT and production records"]
```

All child records are aggregated back to the single target site/date row. The
GIS branch remains a retrospective attribute source until its history is verified.

The 2025 table contains **964 sites with zero remaining wells**, including **266
High** sites. They may still require environmental remediation, equipment removal
or reclamation. Restricting the task to 933 unplugged-site targets leaves only
**73 High / 395 Medium / 465 Low**. That is a different population and class balance.

## 2. What happened to the older “about 1,000 sites” result

The result is preserved in [earlier feasibility](orphaned_well_feasibility.md)
and [September access checks](orphaned_well_access_checks.json). It inspected the
OWP and well-spot GIS archives in memory:

| Earlier check | Site groups |
|---|---:|
| Positive unplugged-well count | 1,368 |
| At least one matched well with a spud date | 1,072 |
| At least one matched well with measured depth | 1,336 |
| At least one matched well with vertical depth | 486 |
| Non-federal, positive unplugged count, with official rank | 988 |

These are different marginal/cohort counts, not a verified joint complete training
table. The attributes were **spud/drilling dates and measured/vertical depth**,
not merely identifiers or record counts. The archives were not retained locally
then. Fresh November downloads are now preserved with hashes; their current
counts differ and are kept in a [separate audit](../intake/2026-11-08_colorado_gis_audit.json).

## 3. Source inventory and downloads

| Source | Local status | Main contribution |
|---|---|---|
| USGS 2026 inventory + XML | Already in original handoff | Documented orphan-well cohort and API/site identifiers |
| ECMC DAD export | Already in original handoff | Well status, class, identifiers and operational dashboard tables |
| Inspection CSV archive | Already in original handoff | Dated site/well inspection history and child condition tables |
| MIT XLSX and metadata | Already in original handoff | Test-time pressures, well status, test type and record dates |
| OWP GIS ZIP | Downloaded 2026-11-08 | Site type/ID, ranks/score, basin, counts and status |
| Well GIS ZIP | Downloaded 2026-11-08 | Spud date, measured/vertical depth, elevation, class and site/API/facility crosswalks |
| FY26/27 briefing | Downloaded; targets extracted | July 2025 labels |
| FY22/23 briefing | Downloaded; targets extracted | July 2021 labels |
| Annual production 2020 and 2024 ZIPs | Downloaded; bounded purpose audit completed | Dated production/activity/status and acceptance/revision fields |
| FY2020 standalone site list | Located/read online; local retrieval timed out | Potential July 2020 targets; not represented as an extracted local dataset |
| Other 17-year briefing links | Supplied index retained | Candidate additional years, not already downloaded tables |

Official Colorado GIS links are
[OWP](https://ecmc.state.co.us/documents/data/downloads/gis/OWP_SHP.ZIP) and
[wells](https://ecmc.state.co.us/documents/data/downloads/gis/WELLS_SHP.ZIP).
The [official download index](https://ecmc.state.co.us/appAssets/data/downloadsExt.txt)
also lists production and regulatory sources. Modern catalog access was restricted
through the web tool; direct official data downloads succeeded. Raw sources are
stored under `data/raw/`; original handoff data remains in place.

The production ZIPs contain roughly 10–11 MB each and were fully CRC-checked.
All acquired files have URLs, retrieval times, response metadata and SHA-256 in
`docs/intake/`. No dependencies were installed, no paid services added, and no
publication or production write was performed.

## 4. Target-led feature coverage

The audit starts with every official target, not with today's surviving orphan
wells. Pre-snapshot parent inspection dates and child event dates must be **strictly
earlier than** the July 1 snapshot. Missing/conflicting dates are excluded from
dated evidence. Historical well membership comes from parent inspection Location
ID plus `WellInfo` API records, with pre-snapshot dates on both.

| Available evidence at site level | July 2025: all 1,897 | July 2025: 933 with wells remaining | July 2021: all 547 |
|---|---:|---:|---:|
| Current GIS Location ID match | 1,786 | 933 | 520 |
| Pre-snapshot site inspection | 1,632 | 907 | 462 |
| Historical inspection-to-well/API association | 1,578 | 900 | 442 |
| Historical API links to current GIS spud-derived age | 1,442 | 868 | 386 |
| Historical API links to current GIS measured depth | 1,506 | 881 | 406 |
| Both age and depth through historical APIs | 1,424 | 859 | 378 |
| Both, excluding sites with shared historical target APIs | 1,393 | 854 | 358 |
| Dated spill quantity category | 312 | 143 | 129 |
| Dated equipment/location condition code | 1,291 | 822 | 318 |
| Dated MIT with availability evidence | 214 | 94 | 85 |
| Prior-calendar-year eligible production reports | 59 | See production availability CSV | 82 |

The age/depth rows demonstrate attribute availability through a plausible historical
identity link; **they do not prove those 2026 GIS values were known in 2025/2021**.
Site-level age and depth availability can come from different wells at that site.

Class coverage matters. In July 2025, all-site age-and-depth coverage is Low 563,
Medium 601, High 260. Among sites with wells remaining, MIT covers only **three
High sites**, so MIT cannot be the sole foundation for that cohort. Full
class-specific counts and exceptions are in the saved JSON audits.

Twenty-nine historical APIs associate with more than one 2025 target, affecting
32 sites; the analogous 2021 audit affects 20 sites. These may reflect history,
shared inspections or attribution errors. They are review cases and grouping
dependencies, not automatically independent wells to duplicate across folds.
Current GIS mapping is corroboration, not proof of historical membership.

## 5. Candidate features and what still needs validation

| Feature group | Actual fields / defensible derivations | Qualification |
|---|---|---|
| Age | `Spud_Date`; oldest/median age at rank cutoff | Current source may be corrected/backfilled; spud date is not continuous service duration |
| Well geometry | `Max_MD`, `Max_TVD`; max/median/site distribution | Current depth may reflect later work; verify units/plausibility and historical versions |
| Well composition | `Well_Class`, historical reported type/status, count of associated wells | Current class/status is mutable; distinguish all wells at a location from orphan wells |
| Context | County/basin from the dated target; geolocation/elevation where vetted | Context/proxies need an ablation; identifiers/operator names are not unconstrained predictors |
| Site conditions | `Locations.Status`, `LocDetail`, equipment fields, explicit corrective-action descriptions | Code meanings and applicability matter; a nonblank code or `EquipNum` is not automatically a count of hazardous equipment |
| Spill history | `SpillAmount`, substance/location descriptions, dated action history | Amount is normally `<= 1 bbl`, `<= 5 bbls`, `>= 5 bbls` or `> 5 bbls`; preserve bounds/categories |
| Environmental observations | Type, description, actions, `EstimatedSpillVolume` | Numeric volumes cover only 19 all-site 2025 targets; units and attribution still need confirmation |
| Bradenhead | Comments and corrective actions in supplied inspection child table | This table has no structured numeric pressure column; text presence is not pressure or failure |
| Mechanical integrity | Start/5-minute/10-minute/final casing pressure, tubing pressure, loss/gain, test reason, dated approval information | Sparse; use coherent test rows and validate units, codes and failure interpretation |
| Reporting/activity | Production days, reported well status, oil/gas/water quantities, report history | Acceptance date and revisions matter; missing report is not zero production |
| History/observation | Document counts, recency, prior actions, missingness indicators | Useful candidate signals but may primarily reflect inspection selection and staff attention |

The DAD `Spud_Data` worksheet is county aggregate information, not per-well spud
dates. Its production worksheet is also aggregate. Reliable per-well dates/depths
come from the GIS or underlying well forms, not from interpreting dashboard counts
as individual attributes. MIT `PlugDepth` describes a bridge/cement plug; it is not
total well depth.

The supplied [MIT metadata](../../data/raw/colorado_ecmc/supplied_2026-10/MITMetaData.pdf)
corrects a particularly important field interpretation: `WellTestStatus` is the
well's operational status during the test (observed values include SI/TA/IJ/PA),
not pass/fail. `FormStatus` carries approval-status information; current values
include APPROVED and Failed variants. Validate the form semantics before treating
those as a physical test-failure feature. The metadata also warns that failed
tests could not be accepted by the old system before March 2015. Earlier history
therefore has outcome-dependent omissions.

The new audit keeps the latest MIT observation as a single coherent row. The
explorer's `groupby(...).last()` can select last non-null fields from different
tests; review that behavior if this part of the explorer is reused.

## 6. Historical augmentation: evidence and limits

The [State Publications Library archive](https://spl.cde.state.co.us/artemis/nrserials/nr1031internet/)
indexes standalone annual lists for 2018–2022 and indicates that later lists are
included in annual reports. The [July 2020 list](https://spl.cde.state.co.us/artemis/nrserials/nr1031internet/nr10312020internet.pdf)
reports 454 sites, 215 remaining wells and Low 78 / Medium 271 / High 105. These
are online document findings, not a locally row-validated extraction. Direct
retrieval and a Chromium navigation attempt timed out. Automatic browser downloads
were disabled. Obtaining that PDF locally remains a useful acquisition task.

Historical FY2020–21/FY2021–22 budget briefings were checked in memory and did
not contain the per-site priority table; a fiscal-year filename alone is not
evidence that the labels are there. The FY2022–23 PDF provides the verified 2021
table. A standalone 2021 memo has inconsistent 547/549 wording; the extracted JBC
table has exactly 547 rows and agrees with its own 236-well narrative total.

Across the locally extracted 2021 and 2025 snapshots:

- 2,444 site-year rows represent **1,965 unique sites**.
- **479** sites appear in both; **182** changed rank.
- **68** 2021 sites are absent from the 2025 table. Do not discard them because
  they disappeared from a newer inventory.
- These are snapshots four years apart, not an annual trajectory or proof that
  ranking policy, program scope and measurement practices remained constant.

Historical reconstruction has several evidence levels:

1. **Dated event approximation:** inspections have event dates back to 2011,
   but current CSV schemas lack receipt/version timestamps. Later edits can be
   attached to an older event. Event-date filtering is useful but not a guarantee
   of exactly what was known then.
2. **Availability-supported records:** MIT has test, receipt, submission and
   approval dates. The audit requires a receipt/submission date and excludes
   records with any known availability/approval date on or after the snapshot.
   This is stronger than filtering test date alone, but not full version history.
3. **Reported-period plus acceptance evidence:** annual production files have
   both the reporting period and `AcceptedDate`. Require both before the cutoff;
   preserve revision flags and investigate superseded records.
4. **Retrospective physical metadata:** current GIS spud/depth can describe a well,
   but historical availability/corrections and later drilling/rework remain
   unverified. Use only after archive/form validation, or as an explicitly labeled
   sensitivity experiment with narrower claims.
5. **Unavailable historical state:** today's rank/score, current status/location
   membership and current inspection intensity must not silently become old inputs.

A sound multi-year design can train on earlier sites/dates and evaluate later
ones, while separately testing new-site generalization. Keep repeated sites and
shared wells/projects appropriately grouped. A prior-rank persistence baseline
is useful only for the explicitly defined known-site re-ranking scenario.

## 7. Production audit: a useful source with limited present coverage

The [2020 ZIP](https://ecmc.state.co.us/documents/data/downloads/production/2020_prod_reports.zip)
contains 706,095 reporting rows; the
[2024 ZIP](https://ecmc.state.co.us/documents/data/downloads/production/2024_prod_reports.zip)
contains 657,012. Audits used historical target-site API associations and required
a complete report month and `AcceptedDate` before each ranking cutoff.

- 2020 reports cover **82 of 547** July 2021 sites; 838 linked reporting rows
  were excluded because period/acceptance timing did not satisfy the cutoff.
  Thus reporting year alone would admit later information.
- 2024 reports cover **59 of 1,897** July 2025 sites: Low 6 / Medium 45 / High 8.
- Nonzero production days occur at 21/29 sites respectively. Most pressure fields
  are blank in these matched populations; only three 2025 sites have a numeric
  water-tubing pressure value. Schema presence is not usable broad coverage.

These prior-calendar-year probes do not establish lifetime production history.
Earlier years might help describe decline, time since production or historic
operations, but require wider acquisition, revision handling and units validation.
Do not use production/pressure as a promised core feature group based on this
limited coverage. No quantity totals were summed across unresolved revisions,
formations or sidetracks.

## 8. Explorer assessment and reuse

The supplied app's USGS API-to-site mapping and six document-count summaries
reproduce from raw inputs. It is meaningful integration/display work, not a
finished model feature pipeline. Its 1,281 site records and the priority target
share Location ID grain, but cover different populations/dates:

- 886 overlapping sites; 1,011 target-only sites; 395 explorer-only sites.
- All overlapping targets have remaining wells. The explorer omits the entire
  zero-remaining-well target group.
- App histories run through September 2026 and are not filtered to ranking dates.
- Official labels, predictions and probabilities are empty. The existing CSV
  hook is not a trained model or inference backend.

Preserve the app as an optional browsing candidate. Reuse verified identifier
techniques and inspect individual joins. Build the training dataset afresh from
the official target population and raw dated records, rather than starting the
whole project over or copying the app's aggregates as model inputs.

## 9. Decision gate and next investigations

Before implementation, resolve:

1. Full orphan-site workflow versus remaining-unplugged-site workflow, including
   the large effect on High-class coverage and environmental-feature relevance.
2. Historical site membership exceptions and whether shared-well/site groups can
   be separated reliably for evaluation.
3. Condition/status code definitions, pressure/volume units, text-derived findings,
   repeat documentation and coherent event aggregation.
4. Historical availability of physical attributes and any exact archived GIS/forms;
   treat event-dated approximations separately from strict as-of records.
5. Additional dated target years, including the 2020 source; ranking-policy and
   cohort changes; broader production history only if its coverage justifies it.
6. A validation plan: chronology, grouped holdouts, majority/context baselines,
   macro F1, High recall, severe errors, calibration and missingness/inspection bias.

Exclude direct rank/score leakage and keep preprocessing/model choice inside the
training portion. Start with a small, interpretable feature set once these gates
are met. Neither thousands of joined records nor broad availability proves that
a model will improve the workflow.

## 10. Reproduction and verification

The standard-library scripts are [target extraction](../../data_build/extract_priority_targets.py),
[site feasibility](../../data_build/audit_site_feasibility.py) and
[production coverage](../../training/research/audit_production_features.py). Run target/site
commands in the root README first. Then:

```bash
python3 scripts/audit_production_features.py --targets data/processed/feasibility_2026-11-08/fy2026_27_priority_targets.csv --links data/processed/feasibility_2026-11-08/historical_site_well_links.csv --production-zip data/raw/colorado_ecmc/production/2024_prod_reports.zip --output-dir data/processed/feasibility_2026-11-08
python3 scripts/audit_production_features.py --targets data/processed/feasibility_2026-11-08/fy2022_23_priority_targets.csv --links data/processed/feasibility_2026-11-08/historical_2021/historical_site_well_links.csv --production-zip data/raw/colorado_ecmc/production/2020_prod_reports.zip --output-dir data/processed/feasibility_2026-11-08/historical_2021
```

PDF layout text was produced with the existing cached pypdf 6.15.0, using
`extract_text(extraction_mode="layout")`; historical pages retained rotated text.
No library was installed. Saved text permits rerunning table extraction with
standard Python; raw PDFs remain available for independent checks.

Outputs retain one row per target site/date, with separate current-GIS and
pre-snapshot fields. They are **availability matrices**, not approved training
tables. Target extraction totals were independently reviewed; cutoff and MIT
date parsing checks passed. Source downloads and incoming-file preservation
have CRC/SHA-256 evidence. No app runtime/browser test, model benchmark, backend
implementation or deployment is claimed.
