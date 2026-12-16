### Data

#### Sources

All site data is public and comes from the Colorado Energy and Carbon
Management Commission (ECMC):

- the Orphaned Well Program GIS file, which lists each orphan site with its
  Location ID, basin, surface owner, remaining well count, and the official
  priority score and category;
- the wells GIS file, which gives each well's status, spud date, depth, class
  and ground elevation;
- the inspection exports, which hold inspection documents and their
  corrective-action and spill records.

Distances to towns use the 2020 Census places for Colorado and its seven
neighboring states. Training and evaluation use one snapshot of these files,
dated November 8, 2026.

#### Layers

The data build writes three layers into one SQLite database.

| Layer | Contents |
| --- | --- |
| Raw | Every source file loaded as published: 46 tables and about 6.5 million rows. No filtering, type conversion or deduplication. |
| Harmonized | Typed dates and numbers and consistent identifiers. Wells and inspections are linked to their sites. Conflicting values are flagged, not resolved by guessing. |
| ML tables | One row per open site with its model inputs, its official category, and its assignment to development or held-out data. |

: {tbl-colwidths="[18,82]"}

Each harmonized row keeps a link to the raw row it came from, so any model
input can be traced back to the source file.

#### Model inputs

The model uses 22 inputs per site, all computed from the snapshot.

| Group | Inputs |
| --- | --- |
| Wells | Remaining wells, total wells, linked wells; oldest and median well age; median and maximum measured depth, median vertical depth; share of wells plugged, shut in or producing; median days since the last status change; median ground elevation; predominant well class |
| Inspections | Days since the last inspection; inspections in the last three years; inspections with a corrective action in the last three years; inspections with a spill record |
| Location | Basin; distance to the nearest town; distance to the nearest town of at least 10,000 residents; surface ownership |

: {tbl-colwidths="[18,82]"}

A missing value is stored as missing. It is never recorded as zero, because
"no inspection on record" and "zero recent inspections" mean different
things, and the model is told which values were missing.
The official score and category are never inputs, and neither are site
names, identifiers or operators.

#### Label and split

The label is the official category. Of the 2,263 open sites in the snapshot,
2,250 have one: 758 Low, 983 Medium and 509 High. The other 13 are unranked
and are the first sites the application flags for review.

Before any modeling, the 2,250 ranked sites were split into 1,800 development
sites and 450 held-out sites, keeping the same mix of categories in each.
