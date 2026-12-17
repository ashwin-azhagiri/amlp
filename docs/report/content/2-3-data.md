### Data

#### Sources

All site data is public and comes from the Colorado Energy and Carbon
Management Commission (ECMC):

- the Orphaned Well Program GIS file, which lists each orphan site with its
  Location ID, basin, surface owner, remaining well count, and the official
  priority score and category;
- the wells GIS file, which gives each well's status, drilling start date, depth, class
  and ground elevation;
- the inspection exports, which hold inspection documents and their
  corrective-action and spill records.

Distances to towns use the 2020 Census places for Colorado and its seven
neighboring states. Training and evaluation use only the baseline snapshot of these
files, dated November 8, 2026. Appendix A lists every source we loaded,
including those we tested and did not use.

#### Layers

The database build pipeline writes three layers into the application database.

| Layer | Contents |
| --- | --- |
| Raw | Every source file stored unchanged: 46 tables and about 6.5 million rows. No filtering, type conversion or deduplication. |
| Harmonized | Typed dates and numbers and consistent identifiers. Wells and inspections are linked to their sites. When two source rows disagree about a site, no value is stored and the site is marked. |
| Model-ready tables | One row per open site with its model features, its official priority category, and its assignment to the training set or the test set. |

: {tbl-colwidths="[18,82]"}

Each harmonized row keeps a link to the raw row it came from.

#### Model features

The model uses 22 features per site, all computed from the baseline snapshot. Appendix B lists
each one.

| Group | Features | What they describe |
| --- | ---: | --- |
| Wells | 14 | How many wells the site has and how many are still to be plugged; the wells' age, depth and status; ground elevation and well class |
| Inspections | 4 | How recently and how often the site was inspected, and how many inspections recorded a corrective action or a spill |
| Location | 4 | The basin, the distance to the nearest town and to the nearest larger town, and who owns the surface |

: {tbl-colwidths="[16,12,72]"}

A missing value is stored as missing and not as zero, because
"no inspection on record" and "zero recent inspections" mean different
things, and the model is told which values were missing.
The official score and category are not features, and neither are site
names, identifiers or operators. Every feature can be recomputed from the
state's GIS files, the inspection exports and the Census places, so the data
refresh can produce all 22 for newly uploaded files.

#### Label and split

The label is the official priority category. Of the 2,263 open sites in the
baseline snapshot, 2,250 have a label: 758 Low, 983 Medium and 509 High. The other 13 are unranked
and are the first sites the application flags for review.

Before any modeling, the 2,250 ranked sites were split into a training set of
1,800 sites and a test set of 450 sites, keeping the same mix of categories in
each. We did not put aside a separate validation set, because the ranked
sites are too few to spare one. Cross-validation inside the training set
takes its place, as described under How choices were made.
