# Colorado Orphan Well Explorer

Interactive map for the CS 590 project *Machine Learning for Orphaned Oil & Gas Well
Priority Ranking in Colorado*. It shows all 1,281 Colorado orphaned-well sites
(1,302 wells) from the USGS 2026 Documented Orphaned Well Database, with each site's
ECMC well, inspection and MIT history.

There are two versions, both built from the same data:

| Version | File | Use it for |
|---|---|---|
| Streamlit app | `app.py` | The class demo and further development (roadmap step 5) |
| Single-file web page | `web/orphan_well_explorer.html` | Sharing a link or opening in any browser, no Python needed |

## Run the Streamlit app

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The map background needs an internet connection; the data is all local.

## What's in it

* **One point per site** (ECMC Location ID), sized by number of wells.
* **Filters:** rank, county, oil and gas field, and "only sites with" spill,
  Bradenhead, environmental or MIT records; search by Location ID, API or well name.
* **Site panel:** official vs. model rank, model confidence per class, top factors,
  the site's wells with links to their ECMC records, regulatory history counts
  and the most recent inspection notes.
* **Color views:** Official rank, Model rank, Official vs. model (colored like the
  confusion matrix on slide 7) and Records on file. Until ranks are added, only
  *Records on file* is available, and every site shows "Not yet ranked".
* **Guardrails:** the "decision support only" banner and a "not in public data"
  note on every site.

## Adding Priority Ranks and model output

Copy `data/ranks_template.csv` to `data/ranks.csv` and add one row per site:

| Column | Example | Notes |
|---|---|---|
| `location_id` | `319645` | ECMC Location ID from the FY 2026-27 orphaned-site list |
| `official_rank` | `High` | Low, Medium or High (staff-assigned label) |
| `rank_fiscal_year` | `FY 2026-27` | Snapshot the rank comes from |
| `predicted_rank` | `High` | Model output; leave blank until the model exists |
| `p_low`, `p_medium`, `p_high` | `0.07`, `0.21`, `0.72` | Class probabilities, summing to 1 |
| `top_factors` | `Spill history:+0.41; Recent MIT pass:-0.20` | Name:value pairs, e.g. SHAP values; positive pushes toward higher priority |

Any column can be blank. The Streamlit app picks up `ranks.csv` on its next start
(or press **C** to clear its cache). For the web page, run `python build_web.py` to
rebuild `web/orphan_well_explorer.html`. Location IDs that don't match an orphaned
site are listed in the console.

## Rebuilding the data

```bash
python prepare_data.py path/to/original_inputs
python build_web.py
```

`original_inputs` is the folder from the project handoff (USGS CSV, `DAD_Export.zip`,
`Inspections_csv.zip`, `MIT.zip`). It takes about a minute.

### How the data is joined

* **Wells to sites:** the USGS `secondary_identifier` field (`OWPSite:319645`) gives
  each well's ECMC Location ID. It matched the Location ID on the well's inspection
  records for 1,265 of the 1,267 wells that have both.
* **Wells to ECMC records:** API10 = `05` + 3-digit county code + 5-digit sequence
  number. All 1,302 wells match ECMC well status.
* **Inspection records:** `WellInfo.csv` links wells to inspection documents
  (`DocNum`); corrective action, spill, environmental, Bradenhead, stormwater and
  complaint tables join on `DocNum`. Counts are inspection documents with at least
  one record of that type. Stormwater counts only rows flagged unsatisfactory,
  violation, failed or inadequate, or with a corrective action.
* **Well names** come from ECMC, because some names in the USGS CSV were changed by
  Excel (for example well `1-1` became `1-Jan`).
* **Oil & gas field** is the most common ECMC field name on a site's inspections. It
  stands in for basin until the rank table, which reports basin, is added.
* **County outlines:** U.S. Census Bureau cartographic boundaries via `us-atlas` 3.0.1.

### Known gaps

* Years in service: the ECMC downloads have no spud dates, so well age isn't shown.
* Population density and water features aren't included yet.
* Site visits, photos and landowner issues aren't in public data.
