# Latest-snapshot model scope and score findings

Updated 2026-11-08. Broader longitudinal reconstruction is deferred at the user's
request. The narrow historical checks below address distribution and score rules.

## Which latest labels?

The FY26/27 briefing's annual table is explicitly **July 1, 2025**, although the
briefing was published December 2, 2025. The earlier 2021 table was an accessible
historical feasibility probe, not a chosen training year or mandatory second
cohort. Neither should be silently substituted for current GIS labels.

The newer GIS was retrieved November 8, 2026 (Last-Modified November 7). Filtering
Location IDs to Planned/In_Progress and excluding any Completed/Federal status
produces a candidate **2,263-site operational cohort**, of which **2,250** have a
score/category and 13 are unranked. This is an export/retrieval snapshot, not an
individual rank's assignment date. Cohort selection remains explicit and reviewable.

## Categories are score bands, not population thirds

| Band | Published score range |
|---|---|
| Low | 0–44 |
| Medium | 45–64 |
| High | 65–100 |

The [IOGCC Colorado description, PDF page 10](https://oklahoma.gov/content/dam/ok/en/iogcc/documents/publications/prioritization_report_7.10.23.pdf#page=10)
documents these bands. Dated state memoranda from
[2018](https://spl.cde.state.co.us/artemis/nrserials/nr1031internet/nr10312018internet.pdf),
[2019](https://spl.cde.state.co.us/artemis/nrserials/nr1031internet/nr10312019internet.pdf),
2020 and 2021 state the same boundaries. They do not establish unchanged weights
or an identical scoring implementation. The downloaded 2025/2026 score pairs
independently corroborate the boundaries.

| Population | Low | Medium | High |
|---|---:|---:|---:|
| July 2021 annual table | 17.18% | 60.51% | 22.30% |
| July 2025 annual table | 39.11% | 43.02% | 17.87% |
| November 2026 candidate ranked open sites | 33.69% | 43.69% | 22.62% |

There is no requirement to force one third into each class. A classifier can
assign a category to a new site from that site's features. Choosing a funded
work portfolio, accounting for budget and nearby sites, is a separate task.

## Numeric scores and alignment

Modern GIS supplies both `PrioritySc` and `PriorityRk`. An independent DBF decode
using exact decimal values found all **3,018 populated pairs** in the current
archive aligned, including all **2,250** scored candidate open sites. No grouped
site has conflicting populated scores/categories; 44/45 and 64/65 boundary cases
were checked. Blank pairs were not counted as successes.

A verified [November 10, 2025 archived ZIP](https://web.archive.org/web/20251110074638id_/https://ecmc.state.co.us/documents/data/downloads/gis/OWP_SHP.ZIP)
adds **2,299** complete numeric pairs, also aligned. Its ZIP member dates are
November 7, 2025; it cannot provide July 2025 or FY2020 scores. The official
July 2019 GIS contains categories only. Earlier numeric history has not been
verified; the current service does not advertise historical-moment queries.

The current GIS contains 3,045 Location IDs. Of the annual table's 1,897 IDs,
1,871 occur in current GIS and 26 do not. Among shared sites, 1,502 categories
agree, 368 differ and one current category is missing. Within-GIS score alignment
does not imply cross-snapshot agreement with an annual PDF.

## Zero remaining wells and usable features

“Zero wells remaining to plug” does not mean the site has no history or no work
left. Previously plugged wells, equipment, contaminated soil, reclamation or
other infrastructure can still matter. Some sites have no associated well;
missing physical attributes must be represented explicitly.

In the latest scored open cohort:

| Subset | Sites | Low / Medium / High | Current GIS age and depth available |
|---|---:|---|---:|
| Wells remaining | 958 | 423 / 450 / 85 | 905 |
| No wells remaining | 1,292 | 335 / 533 / 424 | 979 |

Thus zero-remaining sites are not generally Low: 32.82% are High in this current
cohort, versus 8.87% among sites with wells remaining. The July 2025 equivalents
are 27.6% and 7.8%. These are associations, not evidence that plugging increases
risk or that ranks are refreshed immediately after work.

We have enough labeled sites and candidate attributes to build and meaningfully
evaluate a small model. Useful starting inputs are age/depth, well composition,
remaining-well count, vetted inspection condition codes, dated corrective-action
history, inspection recency and spill-size categories. We do not need NLP or
millions of independent training examples. Exact definitions/missingness and
unresolved site links still need approval in the ML layer.

Keep production out of the first model unless later evidence justifies it. It
has trainable numeric fields, but limited coverage in the audited orphan-site
populations. MIT measurements are also sparse and optional.

Compare a simple three-class baseline with a restrained tree model. Since true
scores are available, score regression followed by the published category bands
is a useful comparison, not a required change to the team's classification scope.
Evaluate macro F1, per-class/High recall and severe High-to-Low errors; score
regression additionally needs score error and category-boundary error analysis.
Never use the official score as an input for predicting its category.

## Deferred questions

Inspection-export completeness, earlier event coverage, overlap among additional
downloads, repeated open sites across all briefings, rank/attribute trajectories,
historic field versions and broader policy-weight changes remain in
[RESEARCH_PLAN.md](research/RESEARCH_PLAN.md). No extended historical model is being built.
