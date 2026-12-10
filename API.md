# API contract

This is the v1 contract between the review UI and the server in `app/server/`.
The [OpenAPI 3.1 contract](docs/openapi.json) holds the request and response
examples, which the UI's mock data is generated from. The server scores sites
with the saved model in `artifacts/model/` through `training/inference.py`. The
UI uses relative `/api/v1` URLs when it shares an origin with the server. A separate development UI can use a configured
base URL and an allowlisted origin. See [OpenAPI 3.1.1](https://spec.openapis.org/oas/v3.1.1.html).

| Method and path | Behavior |
| --- | --- |
| `GET /api/v1/sites` | Browse and search the active catalog. Optional `q` matches a Location ID prefix. Optional `review=needs_review` or `review=changed` filters the queue. Page with `limit` (default 25, maximum 100) and `offset` (default 0). Follow `next_offset` until it is `null`. The review queue sorts High, Medium, Low, and no prediction, then by Location ID string. Other results sort by Location ID string. |
| `GET /api/v1/sites/{location_id}/prediction` | Return the selected site's official category, predicted category, review reasons, evidence and changes for the active snapshot. A known site without an official category can still receive a prediction. |
| `GET /api/v1/sites/{location_id}/inspections` | Return the site's inspection history, newest first, with each inspection's findings and well statuses. Page with `limit` (default 10, maximum 20) and `offset` (default 0); `total` counts all of the site's inspections. Follow `next_offset` until it is `null`. Display only. |
| `GET /api/v1/sites/export` | Return the active snapshot and the complete compact list of the same public site summaries for maps, charts, and filters. Janvi can group, filter, and chart these rows locally. |
| `POST /api/v1/admin/login` | Check an operator's `{"username","password"}` and return a signed bearer token with its expiry. |
| `POST /api/v1/admin/logout` | End the operator token. |
| `GET /api/v1/admin/session` | Return the signed-in operator and the token's expiry, so the UI can tell whether the token still works. |
| `POST /api/v1/admin/refresh` | Start a background import from the backend's configured ECMC inventory sources. **Not available in this release** (`503`); upload the files instead. |
| `POST /api/v1/admin/uploads` | Accept a multipart upload of a GIS pair and start an import. Returns `202` and a job ID. |
| `POST /api/v1/admin/restore` | Republish the November baseline as a job. Returns `202` and a job ID. |
| `GET /api/v1/admin/jobs/{job_id}` | Return a job's status, current processing step, and the resulting snapshot ID or a safe validation error. |
| `GET /healthz` | Return `200` after the service can use the matching model and SQLite release, or `503` while unavailable. |

Location IDs are strings of 1–12 ASCII digits. Keep them as strings in the UI.
Validate IDs and paging parameters before querying. Responses are JSON.
The upload request is multipart. Empty searches return `200` with `items: []`.
Errors use `{"error":{"code":"...","message":"..."}}`. Use `400` with
`invalid_request` for malformed input, `404` with `site_not_found` for an ID
outside the serving snapshot, and `503` with `service_unavailable` for an
unavailable release. Unexpected failures return `500` with `internal_error`.
Display messages to people and branch on the code in client logic.

## Application database

Use the full `data/amlp.sqlite` built with the [onboarding commands](ONBOARDING.md#build-the-application-database).
All application queries and model lookups use this database on the backend host.
It provides the prediction inputs and targets along with the site, coordinate,
well, and inspection records needed for the application.

| App data | Database source |
| --- | --- |
| Open November catalog and official priorities | `research_current_open_sites`, keyed by `location_id`, with `snapshot_id = 'gis_2026_11_08'` |
| Site status, basin, and well counts | `harm_site_snapshots`, restricted to the same snapshot and open catalog |
| Map coordinates and source site names | `raw_ecmc_owp`, restricted to `_raw_source_id = 'owp_2026'`, trimmed `TypeID = 'Location ID'`, and trimmed `SiteID = location_id` |
| Well relationships and attributes | `harm_site_well_links` and `harm_well_observations`, restricted to the November GIS snapshot for current attributes |
| Well operator and full well name | The `raw_ecmc_wells` row each November `harm_well_observations` row came from (`source_id`, `raw_row_number`): `Operator`, `Well_Name` and `Well_Num` |
| County names | `raw_county_boundaries`, Colorado FIPS `08` plus the well API county code |
| Inspection history | `harm_inspections`, joined by `location_id`; use the feature cutoff and provenance for evidence accompanying a prediction |
| Inspection findings | `harm_inspection_children` rows of the site's inspections that carry a result code, comment, corrective action, due date or amount; `wellnamestatuses` rows become per-inspection well statuses |
| Official numeric score | `raw_ecmc_owp` `PrioritySc`, same rows as the site name |
| Model inputs | `training/inference.py`: the base inputs in `ml_features` and the derived inputs in `ml_feature_candidates`, for `dataset_version = 'latest_v1'` |
| Official categories | `ml_targets` for the same dataset version |

For map pins, parse finite numeric latitude and longitude in valid geographic
ranges and collect distinct pairs for each catalog ID. Use a pair only when
exactly one valid pair exists. Preserve `null` for missing or ambiguous coordinates.
The same source currently provides 2,066 sites with one point and 197 with
multiple points. Keep one row per catalog ID in the API even when it joins to
several source records. Preserve conflicting names as unresolved or list the
source observations. The full identity registry includes sites outside the open
catalog, so start application queries from `research_current_open_sites`.
Predictions must equal `training/inference.py` on the same database and model.
Source links can be `null` when a verified per-record link is unavailable.

## What the UI can rely on

- The category strings are `Low`, `Medium`, and `High`. An absent official
  category is `null`. Keep official and predicted labels visually distinct.
  The interface exposes the category as the model result. The numeric regression
  score and uncalibrated probabilities stay in the research workflow.
- `remaining_wells` is an integer or `null`. Preserve the distinction between
  zero and unknown. `coordinates` is a `{latitude, longitude}` object in decimal
  degrees or `null`. Use only a single valid distinct GIS point from the same
  snapshot; leave it `null` when no point can be picked unambiguously. The lookup
  and prediction work either way. The current source has one point for 2,066
  sites and multiple distinct points for 197.
- Site and well details are **display only**. They are never model inputs, and
  the server refuses to start if any of them appears in the model's feature list.
  Every site summary has `site_name` (`null` when missing or when source rows
  disagree), `county` (from the linked wells' API county code, `null` when no
  well is linked), `state` (always `Colorado`) and `well_apis`. `well_apis` lists
  the APIs of the wells linked in the same GIS snapshot, formatted
  `05-CCC-SSSSS`, sorted, and empty when none is linked. The prediction response
  adds `wells`, one entry per linked well: `{api, well_name, operator, status}`.
  `status` is the ECMC facility status code as published (for example `PA`
  plugged and abandoned, `SI` shut in, `TA` temporarily abandoned). `operator` is
  the operator of record in the ECMC well file, `null` when the file says
  `UNKNOWN` or has none. A field whose duplicate source rows disagree is `null`.
  Currently 2,163 of the 2,263 sites have linked wells (2,373 wells, 2,351 with
  an operator).
- `official_score` is ECMC's published numeric priority score behind
  `official_category`, an integer or `null` (2,250 sites have one; the 13
  unranked sites do not). The Low, Medium and High score bands do not overlap.
  It is display only: the score is where the training target comes from, so it
  is never a model input. ECMC does not publish the per-criterion breakdown of
  the score, so the API cannot show which criteria produced it.
- Inspection details are **display only**. The prediction response adds
  `inspection_summary`: `inspection_count`, `first_inspection_date`,
  `last_inspection_date`, `finding_counts` (by kind) and `result_counts` (by
  result code). The summary and the inspections route cover the site's whole
  inspection extract with **no feature cutoff**, so they can include inspections
  after the model's cutoff. `evidence` keeps the cutoff, and the two can differ.
  Each inspection has `document_number` (ECMC DocNum), `inspection_date`,
  `well_statuses` (`{well_api, status}`, the well's status code at that
  inspection, not a result) and `findings`. A finding is
  `{kind, item, result_code, comment, corrective_action, due_date, amount, well_api}`,
  with text as ECMC published it and `null` for blanks. `kind` names the ECMC
  inspection table (`locations`, `correctiveactions`, `spills`, `wellidles`,
  `bradenheads`, `stormwaters`, `tankberms`, `pits`, …). Checklist rows that
  only name an item are left out. Corrective actions have no completion status
  in the extract, so a past due date does not mean the action is still open.
- **Result codes are served as published and are not yet confirmed** against
  ECMC's inspection data guide. Until they are, the UI should show the code and
  label any meaning as unconfirmed. Observed in the data: `S`, `U` and `V` (and
  rarely `SC`) mark inspected items such as WELLHEAD or TANK LABELS/PLACARDS and
  most likely mean satisfactory, unsatisfactory and violation. `Y` and `N` sit on
  rows with no item, whose comments describe leaks ("Active gas release found…"
  for `Y`, "No leaks detected…" for `N`), so they most likely answer a
  leak-or-release question. `wastemanagement` uses `Adequate` and `Inadequate`.
- `snapshot_id` identifies the deployed catalog and feature snapshot. Refreshing
  site, well, or inspection inputs creates a new snapshot even when the model
  stays the same. The release records each source and cutoff separately from
  the date an official priority was assigned. `model_version` identifies the
  fitted classifier and its preprocessing. Both IDs are opaque strings. Clients
  should ignore extra fields and avoid assuming a fixed catalog or feature count.
- Every site summary contains `official_category`, `predicted_category`,
  `change_status` and `review_reasons`. `change_status` is `new`, `changed`,
  `unchanged` or `no_comparison` for the initial snapshot. The first three compare
  with the preceding published inventory. `review_reasons` can contain
  `no_official_priority`, `new_site` and `data_changed`. A nonempty array puts
  an open site in **Needs review**. A model prediction can exist even with
  `no_official_priority`. A ranked site enters the queue when it is newly in
  the open cohort or its material data changes. In this release the reasons are
  recalculated on publication, with no staff acknowledgment state.
- A material change is a new or revised source fact, such as an eligible
  inspection, different well membership or remaining count, or a different
  published category. Elapsed time alone and swapping the model version do
  not create data-change flags. Removed sites leave the active queue and count
  in the import summary. For a changed site, the detail shows available
  before/after evidence and the prior and current source snapshots. Keep
  unknown counts and dates as `null`.
- The export sends a documented, bounded set of public fields, including
  coordinates, categories, remaining wells, review reasons, site name, county,
  state and well APIs. The per-well list stays in the prediction response. This gives
  the frontend freedom to build charts without backend changes per chart.
  Run parameterized SQL inside the service. Keep database access, raw records
  and private training metadata behind the server boundary.

The catalog example shows `GET /api/v1/sites?q=159818`. Prediction examples
include `159818` (official and predicted Medium with the baseline),
`312749` (baseline predicts Medium and official category is `null`), and a valid
but unknown ID. Treat fixture predictions as baseline samples. Model updates can
change predictions without changing the response shape. The current baseline
has no prior serving snapshot, so those examples use `no_comparison`.

## Refresh and upload contract

Both write routes and the job status route require an authenticated operator.
Keep the read routes public. Resolve refresh sources on the server from a
configured allowlist of ECMC URLs. Refresh the site and well GIS exports as a
pair. Keep the last verified inspection extract until a newer source can be
fetched or uploaded, with both source dates visible. A refresh cannot pull from
an arbitrary URL supplied by the browser.

For upload, accept `owp_zip` and `wells_zip` together with `gis_as_of`,
`inspections_zip` with `inspections_as_of`, or both. The fields are archives in
the approved source formats and dates in `YYYY-MM-DD`. For an inspection-only
upload, reuse the active GIS pair. Preserve source hashes, dates, and lineage.
Validate size, allowed archive contents, input schema, event dates, and keys
before processing. Deduplicate inspections by their source document and verified
site attribution. Preserve the distinction between absent records and zero counts.

Both routes return `202` with `{ "job_id": "…", "status": "queued" }` and a
`Location` header pointing to the status URL. Job state progresses through
`queued`, `running`, and `succeeded` or `failed`. The status response includes
`stage`, `snapshot_id` on success, and counts for added, removed, changed and
needing review. `error` is populated on failure. Enforce one active import at a
time with `409 import_in_progress`. Use `400 invalid_request` for invalid input,
`413 upload_too_large` for the upload limit, `401` / `403` for operator access,
and `404 job_not_found` for an unknown job.

The import validates and stages the sources, rebuilds features, scores with the
selected saved model, and compares source facts against the active snapshot.
Publish the candidate snapshot atomically after checks pass. The read API
keeps serving the current snapshot until publication. On failure, retain it
and return a safe job error. A duplicate effective import succeeds with the
existing snapshot ID and zero new changes. Keep the active release and previous
release durable across restarts. This can be file or object storage with one
worker for the demo. A managed database can follow if we need shared writes.

### What this release implements

- **Operator accounts.** Create them with
  `app/server/serve_api.py --add-operator FILE --user NAME` (salted PBKDF2 hashes;
  keep the file outside Git) and start the server with
  `--operator-credentials FILE`. Without it, every admin route answers `503`.
- **Sign-in.** `POST /api/v1/admin/login` returns
  `{token, token_type: "Bearer", username, expires_at}`. Send
  `Authorization: Bearer <token>` on the admin routes. Tokens are signed with a
  server secret (`AMLP_TOKEN_SECRET`, or a random one per start, which signs
  everyone out on restart), expire after `--token-ttl` seconds (default 3600) and
  end at logout. Five failed sign-ins from one client in five minutes answer
  `429 too_many_attempts`. A viewer's credentials on an admin route answer
  `403 operator_required`. A valid operator token also passes viewer sign-in, and
  `401` responses on admin routes use `WWW-Authenticate: Bearer`, so browsers do
  not show a password pop-up.
- **Upload.** `owp_zip`, `wells_zip` and `gis_as_of` are required.
  `gis_as_of` must be a date after the active snapshot's and not in the future.
  Inspection uploads answer `400` for now: the inspection extract is carried
  forward with its 2026-11-08 feature cutoff (the conservative option in the
  ROADMAP's open decision), so predictions change only when GIS facts change.
  Uploads above `--max-upload-mb` (default 100) answer `413`.
- **Job.** One worker runs one job at a time (`409` otherwise). Stages:
  `validating` (archive checks, blocking data problems, comparison with the
  active snapshot's pair), `building_features` (the baseline must still rebuild
  exactly, then the new pair is built by `app/server/snapshot_builder.py`),
  `scoring` (the saved classifier scores every site and the snapshot passes the
  serving checks) and `publishing`. `counts` has added, removed and changed
  sites and the size of the new review queue.
- **Publication.** The snapshot is written to `--store` (default
  `data/serving/`, ignored by Git), then the active pointer moves and the
  read API switches in one step. Viewers keep browsing the previous snapshot
  until then. New sites get `change_status: "new"` and `new_site`; sites with a
  material change get `"changed"`, `data_changed` and their `changes`; removed
  sites leave the catalog. `?review=changed` lists new and changed sites.
- **Duplicates, restore and restart.** Files identical to the active data
  succeed with the active `snapshot_id` and zero counts. Restore moves the
  pointer back to November; uploading an already published pair again moves it
  forward without rebuilding. A restart serves the active snapshot again (or the
  baseline if its file fails its checksum) and marks interrupted jobs as failed.
- **Not yet:** fetching from ECMC (`/refresh`), inspection uploads,
  `model_release.json` and site `attributes` (ROADMAP section 3).

## Internal import handoff

At the refresh milestone, the team will agree on staging and publication within
the full application database. The worker must validate imported records and
prepare compatible features before the active snapshot changes. The table below
records the logical handoff requirements for that work.

| Candidate input | Required contents |
| --- | --- |
| `manifest.json` | `schema_version`, `snapshot_id`, `base_snapshot_id`, `feature_schema_id`, `as_of`, and `sources`. Each source record has an identifier, SHA-256, retrieval date, and source cutoff where known. `base_snapshot_id` names the active release used for the comparison. |
| Staged site records | One row per open `location_id`. Include official category, remaining wells, coordinates, last recorded inspection date, recent inspection count, and source URL where available. Use `NULL` for unavailable values. |
| Staged feature records | One feature row per catalog ID, with provenance and quality flags. Keep the existing [baseline feature definitions](docs/archive/FEATURES.md#trained-submission-models-latest_v1). The worker calls the shared feature builder maintained with the model. |
| Staged change records | Rows keyed by `location_id` and changed field, using the before/after values in the API. Include added and removed IDs so serving can construct the job summary and review views. Compare actual source facts with the base release. |

For initial development, use the full November database and its `latest_v1`
feature rows. Keep the training dataset version in model metadata. A new serving
snapshot can reuse the same model when its ordered feature schema matches.
Serving checks unique ID coverage, compatible schema, source hashes, and the
base snapshot before scoring and switching the active release. An import based
on a stale active snapshot must be compared again before publication.

## Backend acceptance checks

- Compare API predictions against the saved CLI on the two known sample IDs.
  Check that the catalog, feature rows, and labels share the same snapshot and
  that the catalog still includes known but unranked sites.
- Verify stable paging, prefix matches, an empty result, invalid parameters,
  a missing official category, and a missing map pin. Verify `400`, `404`, and
  unavailable-release responses with the matching error shape.
- Validate the model checksum, ordered feature schema, and dataset version at
  startup. Open SQLite read-only, bind query parameters, and load only the
  trusted model packaged with the release. Keep raw records, training splits,
  internal exceptions, file paths, and pickles outside the HTTP responses.
- Serve the previous compatible code, model, and database together if a release
  or smoke check fails. Deployment checks are in [DEPLOYMENT.md](docs/DEPLOYMENT.md).
- Check that a ranked site enters review after an eligible data change, an
  unranked site remains flagged after a prediction, and a repeated refresh
  leaves the snapshot and existing flags intact. Check that a failed upload
  preserves the active snapshot and that public visitors cannot start jobs.
