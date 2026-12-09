# Review UI (frontend)

Frontend for the Colorado orphan-site review queue. Owner: Janvi. Contract:
[API.md](../../API.md) and [docs/openapi.json](../../docs/openapi.json).

Plain ES modules with no build step and no Node.js requirement. Any static file
server works.

## Layout

| Path | Purpose |
| --- | --- |
| `src/api/client.js` | The one API client. Every view calls this; mocks and the live service share it. |
| `src/api/mock.js` | `createMockFetch()`: an in-browser fake of the v1 API, built on the contract examples. |
| `src/api/fixtures.js` | Generated from `docs/openapi.json`. Do not edit by hand. |
| `src/api/index.js` | `createClientFromUrl()`: picks mock or live from the page URL. |
| `tools/build_fixtures.py` | Regenerates `fixtures.js` after the contract changes. |
| `tests/index.html` | Browser tests for the client against the mock. |

## Run the tests

From the repository root:

```bash
python3 -m http.server 8765 --bind 127.0.0.1 --directory apps/review_ui
```

Open <http://localhost:8765/tests/index.html>. The tab title shows `PASS n/n`.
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
| *(none)* or `?api=mock` | Mock, November baseline |
| `?api=mock&scenario=refreshed` | Mock after an illustrative refresh (`159818` changed, new site `900002`) |
| `?api=mock&scenario=unavailable` | Every call returns `503 service_unavailable` |
| `?api=mock&latency=1500` | Slower mock responses, to check loading states |
| `?api=live` | Same-origin service at `/api/v1` |
| `?api=live&apiBase=http://localhost:8000` | Separate dev server (its CORS allowlist must include this origin) |

The mock accepts the operator token `mock-operator` for admin routes. The real
token is kept in memory only (`setOperatorToken`), never in storage or the URL.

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
