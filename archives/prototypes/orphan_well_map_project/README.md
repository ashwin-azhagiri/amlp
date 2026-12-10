# Colorado Orphaned Well Priority Map: code

The interactive map and Priority Rank model for the CS 590 Orphan Well Project.

**Just want the map?** Open `output/orphan_well_map.html` in any browser. It is self-contained, so you can also upload it to Netlify or GitHub Pages as `index.html`.

## Folders

| Folder | Contents |
|---|---|
| `code/` | Python pipeline, map template and builders |
| `data/` | Colorado's ranked site list (Table 4), the FY25 work table (Table 1), an example upload file, county boundaries |
| `output/` | Finished map, model results, predictions, browser model |
| `vendor/` | Leaflet 1.9.4 and Leaflet.markercluster 1.5.3 (inlined into the map) |

## Run it

```bash
pip install -r requirements.txt
```

The steps that read ECMC/USGS data need the raw downloads extracted into one folder, `RAW`: `BasicInfo.csv`, `WellInfo.csv`, the other inspection CSVs, `dailyActivityDashboard.xlsx` and `MIT.xlsx`, from the handoff's `Inspections_csv.zip`, `DAD_Export.zip` and `MIT.zip`.

```bash
# 1. Labels and work tables from the JBC FY2026-27 briefing (pdftotext -layout briefing.pdf b.txt)
python code/parse_priority_table.py b.txt data/sites_labels.csv
python code/parse_work_table.py     b.txt data/site_work_fy25.csv

# 2. Features (records dated before July 1, 2025 only)
python code/build_features.py     --data RAW --usgs RAW/US_orphaned_wells_2026.csv --out output --cutoff 2025-07-01
python code/build_site_dataset.py --data RAW
python code/site_apis.py          --data RAW

# 3. Models
python code/train_models.py           # 5 models, CV metrics, out-of-fold predictions
python code/grouped_cv_check.py       # generalization to unseen operators
python code/export_browser_model.py   # compact random forest for in-browser scoring

# 4. Map
python code/make_map_data.py --features output/wells_features.csv --counties data/counties.json \
    --labels data/sites_labels.csv --preds output/site_predictions.csv --out output
python code/build_map.py --leaflet vendor/leaflet --markercluster vendor/markercluster

# 5. Optional Streamlit app
streamlit run code/streamlit_app.py
```

## How the map works

- A single HTML file in plain JavaScript, with no framework and no server.
- **Leaflet** draws the map. Colorado county outlines (U.S. Census) replace street tiles, so the page needs no outside map images.
- **Leaflet.markercluster** groups nearby points by screen distance: 50 px when zoomed out, 35 px at regional zoom, 20 px at county zoom, and no grouping from zoom 12 on. Each bubble's ring is an SVG donut showing the mix of the current color category.
- The upload feature scores new sites with the random forest exported to JSON (`output/browser_model.json`). The JavaScript scorer matches Python to within 0.005 probability.

Results and caveats are in `RESULTS.md`.
