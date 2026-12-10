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
| `src/views/*.js` | One file per page: `queue`, `site`, `map`, `charts`, `admin`. |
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
| `tests/ui.html` | Interaction tests that render the real pages. |
| `tests/a11y.html` | axe-core WCAG 2.1 AA scan of every page and admin state, plus focus checks. |
| `vendor/axe-core/` | axe-core 4.14.1 (MPL-2.0, license included), used only by `tests/a11y.html`. |

## Safety and accessibility rules

- Never put API or file data into HTML strings. Build elements with `h()`,
  which inserts text as text. Leaflet treats string tooltips and popups as
  HTML, so pass it an element (see `markerLabel` in `src/views/map.js`).
- Only `http(s)` URLs become links.
- Text must meet WCAG AA contrast (4.5:1) in both themes. Solid official badges
  use `--on-category` for their text; do not fade text with `opacity`.
- When a page replaces the element that had focus (sign-in, job results),
  move focus to the new heading or field.
- `tests/a11y.html` must pass in light and dark mode before merging.

## Add a page

1. Create `src/views/<name>.js` that exports `title` and
   `render({ client, getExport, refreshData, mode, params, query, container })`.
   Append the page's elements to `container`; wrap API calls in
   `loadInto(element, async () => content)` to get loading and error states.
2. Add a route and a nav item in `src/main.js`.
3. Format categories, well counts and dates with `src/ui/format.js` so every page
   treats `null` the same way.

`getExport()` returns the site export once per page load, shared by the map, charts
and header. `refreshData()` drops that cache; the admin page calls it after a
publish or restore so every page shows the new snapshot.

## Run the tests

With the server above running, open these pages. Each tab title shows `PASS n/n`.

| Page | Covers |
| --- | --- |
| <http://localhost:8765/tests/index.html> | API client, mock, Colorado snapshot and display rules |
| <http://localhost:8765/tests/ui.html> | Clicking through the real pages: queue filters from chart links, sorting and paging, site Previous/Next, chart links, map checkboxes and Find, site inspection history and Load more, admin sign-in, upload, failed import and restore, markup in source data staying plain text |
| <http://localhost:8765/tests/a11y.html> | Accessibility: axe-core WCAG 2.1 A/AA rules on the queue, lookup, site detail, map, charts and admin page (sign-in, error, signed in, job result), and where focus lands after sign-in, sign-out and a finished job. Run it once more with the system in dark mode; the title shows which theme was checked |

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

In mock mode, sign in on `#/admin` as `demo` / `demo-password` (mock only).
The mock also accepts the token `mock-operator` directly, for tests. The real
token is kept in memory only (`setOperatorSession`), never in storage or the
URL, so reloading the page signs the operator out of that tab. Any 401 from an
admin route clears it.

## Site inspection history

Site detail shows the official score next to the official category, then an
Inspection history section: the `inspection_summary` from the prediction
(count, first and most recent date, findings by kind), then pages of
`GET /api/v1/sites/{id}/inspections` with **Load N more**. Each inspection
lists its well statuses and findings; corrective actions show their due date
in bold. Result codes are shown raw, with a reading marked "unconfirmed"
(`RESULT_CODE_LABELS` in `src/ui/format.js`) until ECMC confirms the code
list; colors stay neutral on purpose. The history covers the full ECMC extract,
while the model's inspection inputs use the November 8, 2026 cutoff, and the
page says so.

## Operator page (`#/admin`)

The header shows "Data as of {gis_as_of} · {snapshot_id}" and an **Operator
sign-in** link (it reads **Admin (name)** once signed in). The page:

1. Signs in with `POST /api/v1/admin/login`, showing the API's message on 401
   (wrong password) and 429 (too many attempts). "Signed in as X · expires
   HH:MM" and **Sign out** (`POST /admin/logout`) follow.
2. Shows the active snapshot, GIS date, site count and comparison snapshot.
3. Uploads `OWP_SHP.ZIP` and `WELLS_SHP.ZIP` with their GIS as-of date through
   `uploadSources`. Inspections are carried forward from the last extract, so
   there are no inspection fields.
4. Follows the job: Validating files → Building features → Scoring sites →
   Publishing. On success it shows the new, removed, changed and needs-review
   counts, links to `#/queue?filter=changed` and reloads the export. A failed
   job shows its message and "The active data is unchanged". Uploading files
   that are already published says "These files match the data already
   published". 409 (another import running) and 413 (too large) show the
   API's message.
5. **Restore baseline** asks for confirmation, then republishes the November
   snapshot as a job.

To try it against the real API, create an operator and start the server (the
password file belongs outside the repository):

```bash
uv run --locked python scripts/serve_api.py --add-operator ~/amlp-operators.json --user admin1
uv run --locked python scripts/serve_api.py --port 8000 --operator-credentials ~/amlp-operators.json --allow-origin http://localhost:8765
```

Then open <http://localhost:8765/?api=live&apiBase=http://localhost:8000#/admin>.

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
