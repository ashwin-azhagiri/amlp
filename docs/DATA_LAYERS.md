> Population follow-up: added raw_census_county_population (3,195 source rows),
> harm_county_population (64Colorado counties), and ml_population_features
> population_v1 (2,263sites). Source bytes/metadata and raw immutability guards
> appended. The initial warehouse counts below describe the pre-Census baseline.

# SQLite data layers

Working database: [`data/amlp.sqlite`](../data/amlp.sqlite). Python's built-in
`sqlite3` is sufficient; no database server or new dependency is required.
Original files remain preserved. Raw and harmonized layers are complete and
verified. The ML layer is populated as frozen `latest_v1`; both models are evaluated. The database is about
4.5 GiB; [integration evidence](intake/2026-11-08_sqlite_integration_checks.json)
records integrity, lineage, counts and query timings. All 33 focused tests pass (including ML dataset/model checks).

## Raw: `raw_*`

The raw layer contains full source exports, not only the final modeling cohort:
all 21 inspection CSVs, all 12 DAD worksheets, MIT, USGS national inventory,
current/archived GIS, both production years, two extracted annual priority tables,
saved PDF page text and supplied explorer data. This is about 6.53 million records
at different native grains; it is not 6.53 million training examples.

There are 46 raw tables, 67 source components and 6,532,911 raw rows, including
18 original-file artifact records. Each row retains `_raw_source_id`,
`_raw_row_number`, and `_raw_metadata_json`.
Source column names and textual values are retained. Excel date serials, cell
types/styles/formulas and shared-string metadata remain raw. DBF padding and
deleted-record flags are retained. Header collisions have an explicit original
header mapping. No raw cohort filter, type coercion or deduplication is applied.

`raw_source_artifacts` also stores the original bytes of all 18 registered source
files as BLOBs. The database is self-contained for those artifacts, including
original ZIP members, geometries and PDF pages not parsed into tables. SHA-256
hashes agree with the preserved files. Unrelated briefing expenditure/work tables
have not been extracted as relational tables; their original PDFs are preserved.

`meta_sources`, `meta_raw_tables`, `meta_lineage`, and `meta_snapshots` record
paths, hashes, schemas, source/member names, counts and snapshot-date evidence.
Unknown export dates remain unknown. Reporting year, event date, receipt date,
archive capture and rank snapshot are distinct concepts.

## Harmonized: `harm_*`

The harmonized layer uses canonical identifiers and typed dates/numbers, while
preserving raw-row links and original grain:

| Tables | Grain / role |
|---|---|
| `harm_sites`, `harm_wells` | Location ID and Colorado API10 identity registries |
| `harm_site_snapshots`, `harm_site_labels` | One Location ID per source snapshot; annual categories and GIS score/category snapshots stay separate |
| `harm_owp_assets` | Original typed OWP asset observations; pit/pipeline/spill IDs are not Location IDs |
| `harm_well_observations` | Source-specific physical/status observations; Facility ID stays distinct from Location ID |
| `harm_usgs_inventory` | National inventory projection; only Colorado IDs enter the Colorado registries |
| `harm_inspections`, `harm_inspection_wells` | Inspection document plus source well/document observations |
| `harm_inspection_children` | Individual child-table observations, retaining their record kind |
| `harm_site_well_links` | Explicit current-GIS or historical-inspection relationship evidence |
| `harm_mit_tests` | Individual test/form observation, with event and availability dates |
| `harm_production_reports` | Original monthly report observations, retaining formation, sidetrack, acceptance and revision fields |
| `harm_dad_inspection_observations` | Dashboard inspection observations linked where possible to the primary inspection export |
| `harm_dad_activity_observations` | Typed permits, notifications, enforcement, incidents and operational records |
| `harm_dad_county_summaries` | County or county/municipality/month summaries; never treated as individual well production |

Conflicts and malformed identifiers/dates are flagged; values are not invented.
Incomplete relationships remain unresolved. Production revisions are not summed
or arbitrarily deduplicated. Spill bounds remain bounds/categories. Operational
well status during an MIT is separate from test approval status.

## ML: `ml_*` — implemented

`ml_dataset_registry` reserves versioned cohort, feature, target and split
definitions. It contains frozen `latest_v1`. `ml_features` has 2,263 rows, `ml_targets`
and `ml_splits` each have 2,250; 1,800 development sites use three stored folds
and 450 are final test. Thirteen unranked sites are prediction-only.
See [MVP results](MVP_RESULTS.md) for evaluation and usage.
Research availability CSVs are not automatically approved training datasets.

The first model should remain small: roughly 2,250 latest ranked open sites and
about 8–12 vetted site features. Start with physical well/site attributes and
readable inspection condition/history fields; production is optional and excluded
from the initial proposal because coverage is sparse. Do not expose the official
score as an input when predicting its category.
The [midterm snapshot](MVP_RESULTS.md) uses two independent models with shared
features and splits: scaled-sigmoid score regression and random-forest category
classification.

## Query and rebuild

Example read-only access:

```python
import sqlite3
db = sqlite3.connect("file:data/amlp.sqlite?mode=ro", uri=True)
print(db.execute("SELECT * FROM meta_pipeline_state").fetchall())
print(db.execute("SELECT priority_rank, count(*) FROM research_current_open_ranked_sites GROUP BY priority_rank").fetchall())
```

More queries: [`sql/research_queries.sql`](../sql/research_queries.sql).
The snapshot includes the preserved inputs under `data/raw/`, the
[original handoff inputs](../archives/orphan_well_project_handoff/original_inputs/),
the extracted budget tables, and the explorer reference data. Existing
warehouses may still record the original root-level handoff paths. The builder
resolves those paths in the archive when verifying stored source artifacts.
Rebuild in a fresh checkout from its root directory. The builder writes its
validation report into `docs/intake/`.

```bash
uv sync --locked
uv run --locked python -B scripts/build_research_db.py --database "$PWD/data/amlp_rebuild.sqlite" --phase all
uv run --locked python -B scripts/build_ml_dataset.py --database data/amlp_rebuild.sqlite --output-dir artifacts/rebuild
uv run --locked python -B scripts/inference.py --database data/amlp_rebuild.sqlite --prepare
uv run --locked python -B -m unittest discover -s tests -v
```

The `--prepare` step adds the derived inputs that the current model needs. Run
it once after the two build commands.

This rebuilds the raw and harmonized baseline and the evaluated `latest_v1`
dataset. The optional Census features and development experiments are separate
steps. See [add_population_features.py](../scripts/add_population_features.py) and
[explore_ml_improvements.py](../scripts/explore_ml_improvements.py). For inference
with the saved model and the application API, use the full rebuilt database.
[Onboarding](../ONBOARDING.md#build-the-application-database) gives the
standard application setup at `data/amlp.sqlite`.
Allow extra disk space above the roughly 4.6 GiB warehouse
size for SQLite's temporary files during the full rebuild.

A rebuild from staged files on December 2, 2026 passed SQLite integrity and
foreign key checks. The regenerated `ml_features`, `ml_targets` and `ml_splits`
matched the frozen November 8 table hashes. The baseline build took about seven
minutes on this machine with the existing locked Python environment.

Imports are streamed/batched. Raw source/row keys and harmonized relationship
indexes support targeted queries; inference will use small materialized ML tables,
not scan millions of raw observations. The database need not fit entirely in RAM.
Existing raw rows are protected from updates/deletes after harmonization; new
snapshots must be appended as new sources. The generated warehouse is excluded
from Git.
Replacement inserts cannot overwrite existing raw keys either. Measured local
latest-label lookup was about 0.4 ms and class-distribution query about 3 ms;
these are illustrative local checks, not a production concurrency benchmark.
