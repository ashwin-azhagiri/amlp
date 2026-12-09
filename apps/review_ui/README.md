# Review UI (frontend)

Frontend for the Colorado orphan-site review queue. Owner: Janvi. Contract:
[API.md](../../API.md) and [docs/openapi.json](../../docs/openapi.json).

Plain ES modules with no build step and no Node.js requirement. Any static file
server works.

## Run the app

From the repository root:

```bash
python3 -m http.server 8765 --bind 127.0.0.1 --directory apps/review_ui
```

Open <http://localhost:8765/>. It starts on the review queue with mock data.
The map tiles come from OpenStreetMap, so the map needs an internet connection;
everything else works offline.

| Page | Address | Shows |
| --- | --- | --- |
| Review queue | `#/queue` (`?filter=needs_review`, `changed`, `all`) | Sites needing review, sorted by the API |
| Site lookup | `#/sites`, `#/sites?q=1598` | Search by Location ID or prefix |
| Site detail | `#/sites/159818` | Official vs. model category, site record, evidence, changes, snapshot |
| Map | `#/map` (`?color=official\|agree`, `&county=Weld`, `&base=satellite\|topo\|none`, `&cluster=1`, `&site=159818`) | Sites with a single GIS point (the rest listed under the map). Merged from the published Colorado Orphaned Well Map: color by model, official or model vs. official; county filter and clickable county outlines; Streets, Satellite, Topographic or counties-only basemap; grouped points; summary tiles; Find with suggestions; a details card per site. Not carried over: the USGS wells layer, FY2024-25 work filters (not in the API) and site upload (outside the first release). |
| Charts | `#/charts` | Counts by category, review reason and remaining wells, and an official-vs-model table |

### Site names and well APIs

Field names follow Sam's `sam/site-details` branch. Each site summary has
`site_name`, `county`, `state` and `well_apis` (`05-CCC-SSSSS`); the prediction
response adds `wells`: `{api, well_name, operator, status}` (`operator` is
`null` when the ECMC file says UNKNOWN). The local Colorado data is built with
the same rules and matches that server for all 2,263 sites. Site lookup and the
map's Find box accept a Location ID, part of a site name or a well API; the
queue shows a Site name column; clicking a map point opens a details card
(name, API, lat/long, county; operator and well status load from the site's
prediction) with Open details, Directions, Copy lat/long and Share link; site
detail adds a Wells table. Until `sam/site-details` is merged, `?api=live`
against `main`'s server falls back to Location IDs.

## Layout

| Path | Purpose |
| --- | --- |
| `index.html` | App page. Loads Leaflet and `src/main.js`. |
| `src/main.js` | App shell, navigation and route table. |
| `src/router.js` | Hash router (`#/path?query`), works on any static server. |
| `src/views/*.js` | One file per page: `queue`, `site`, `map`, `charts`. |
| `src/ui/dom.js` | `h()` element builder. Text is never parsed as HTML. |
| `src/ui/format.js` | Shared display rules: category badges, null vs. zero, dates, labels. |
| `src/ui/states.js` | Shared loading, empty and error states (`loadInto`). |
| `src/styles.css` | Styles with light and dark themes. |
| `src/api/client.js` | The one API client. Every view calls this; mocks and the live service share it. |
| `src/api/mock.js` | `createMockFetch()`: an in-browser fake of the v1 API, built on the contract examples. |
| `src/api/fixtures.js` | Generated from `docs/openapi.json`. Do not edit by hand. |
| `src/api/index.js` | `createClientFromUrl()`: picks mock or live from the page URL. |
| `vendor/leaflet/` | Leaflet 1.9.4, copied from `apps/orphan_well_map_project/vendor`. |
| `tools/build_fixtures.py` | Regenerates `fixtures.js` after the contract changes. |
| `tests/index.html` | Browser tests for the client, mock and display rules. |

## Add a page

1. Create `src/views/<name>.js` that exports `title` and
   `render({ client, getExport, params, query, container })`.
   Append the page's elements to `container`; wrap API calls in
   `loadInto(element, async () => content)` to get loading and error states.
2. Add a route and a nav item in `src/main.js`.
3. Format categories, well counts and dates with `src/ui/format.js` so every page
   treats `null` the same way.

`getExport()` returns the site export once per page load, shared by the map and charts.

## Run the tests

With the server above running, open these pages. Each tab title shows `PASS n/n`.

| Page | Covers |
| --- | --- |
| <http://localhost:8765/tests/index.html> | API client, mock, Colorado snapshot and display rules |
| <http://localhost:8765/tests/ui.html> | Clicking through the real pages: queue filters from chart links, sorting and paging, site Previous/Next, chart links, map checkboxes and Find |

Python's server lets the browser cache files, so after editing code press
Cmd+Shift+R (Ctrl+Shift+R on Windows) before rerunning, or the old code runs.
The Python check that fixtures match the contract runs with the other tests:

```bash
uv run --locked python -B -m unittest tests.test_review_ui_fixtures -v
```

After `docs/openapi.json` changes, regenerate the fixtures:

```bash
uv run --locked python apps/review_ui/tools/build_fixtures.py
```

## Mock or live

Pages choose the data source from the URL:

| URL parameters | Data |
| --- | --- |
| *(none)* | **Colorado November 8, 2026 snapshot**, all 2,263 open sites, from `data/colorado_gis_2026_11_08.json` |
| `?scenario=baseline` | Only the OpenAPI example sites, plus synthetic site `900001` |
| `?api=mock&scenario=refreshed` | Mock after an illustrative refresh (`159818` changed, new site `900002`) |
| `?api=mock&scenario=unavailable` | Every call returns `503 service_unavailable` |
| `?api=mock&latency=1500` | Slower mock responses, to check loading states |
| `?api=live` | Same-origin service at `/api/v1` |
| `?api=live&apiBase=http://localhost:8000` | Separate dev server (its CORS allowlist must include this origin) |

The mock accepts the operator token `mock-operator` for admin routes. The real
token is kept in memory only (`setOperatorToken`), never in storage or the URL.

## Colorado snapshot

`data/colorado_gis_2026_11_08.json` is the full November Colorado cohort in the
API's export and evidence shapes, so the pages can be built and checked at real
scale before the backend is running. It is generated only from the full
application database `data/amlp.sqlite` (see
[Build the application database](../../ONBOARDING.md#build-the-application-database))
and the saved model. It does not use the removed compact database. Rebuild it
after the database or model changes:

```bash
uv run --locked python apps/review_ui/tools/build_colorado_snapshot.py
```

| Field | Source (per "Application database" in [API.md](../../API.md)) |
| --- | --- |
| Open catalog, official category, remaining wells | `research_current_open_sites`, snapshot `gis_2026_11_08` (13 sites have no official category) |
| Coordinates | `raw_ecmc_owp`, source `owp_2026`, `TypeID = 'Location ID'`; set only when a site has one distinct valid pair (2,066 of 2,263) |
| Last inspection date, inspections in 3 years | `ml_features` (`latest_v1`): cutoff 2026-11-08 minus `inspection_recency_days`, and `recent_inspection_count` |
| Model suggestion | Saved `artifacts/latest_v1` classifier on `ml_features`, checksum-verified as in `scripts/predict.py` |

`tests/test_review_ui_fixtures.py` fails if the file drifts from the database,
and skips that check when `data/amlp.sqlite` has not been built.
Most ranked sites were in the model's training data, so official-vs-model
agreement on this snapshot overstates accuracy; the Charts page says so.

## Mock data

| Location ID | Case | Source |
| --- | --- | --- |
| `159818` | Ranked, official and predicted Medium, 0 remaining wells | OpenAPI `ranked` (and `ranked_changed` when refreshed) |
| `312749` | No official category, predicted Medium | OpenAPI `unranked` |
| `9999999999` (or any other) | Valid ID outside the snapshot → `404 site_not_found` | OpenAPI error example |
| `900001` | **Synthetic.** No map pin, unknown remaining wells, null evidence | Mock only |
| `900002` | **Synthetic.** New site after refresh, no official category | Mock only |

Job IDs `import-example`, `import-example-running` and `import-example-failed`
return the contract's job examples. A refresh or upload started in the mock
moves through `queued`, the running stages and `succeeded`, then switches the
mock to the refreshed snapshot. Uploading an empty archive fails at
`validating` and leaves the active snapshot in place.

The refresh, upload and job routes belong to the later data-refresh milestone
in [ROADMAP.md](../../ROADMAP.md). They are in the client and mock so the
operator UI can be added then without changing the client, but the first
deliverable only needs ranked, unranked and missing-data cases.

Assumption to confirm with Sam (backend): `review=changed` returns sites whose
`change_status` is `new` or `changed`.
