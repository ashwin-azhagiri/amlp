// Browser tests for the API client against the mock. Open tests/index.html
// through a local server (see apps/review_ui/README.md).

import { ApiError, createApiClient } from "../src/api/client.js";
import { createMockFetch } from "../src/api/mock.js";
import fixtures from "../src/api/fixtures.js";
import { h } from "../src/ui/dom.js";
import { categoryBadge, formatWells } from "../src/ui/format.js";
import { summarize, wellBucket } from "../src/views/charts.js";

const tests = [];
const test = (name, fn) => tests.push({ name, fn });

function assert(condition, message) {
  if (!condition) throw new Error(message);
}
// JSON with object keys sorted, so key order does not affect equality.
function canonical(value) {
  return JSON.stringify(value, (key, v) =>
    v && typeof v === "object" && !Array.isArray(v)
      ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, v[k]]))
      : v,
  );
}
function equal(actual, expected, message = "") {
  const a = canonical(actual);
  const e = canonical(expected);
  if (a !== e) throw new Error(`${message} expected ${e}, got ${a}`);
}
async function rejects(promise, code, status) {
  try {
    await promise;
  } catch (error) {
    assert(error instanceof ApiError, `expected ApiError, got ${error}`);
    equal(error.code, code, "error code");
    if (status !== undefined) equal(error.status, status, "status");
    assert(error.message.length > 0, "error message is empty");
    return error;
  }
  throw new Error(`expected ${code}, but the call succeeded`);
}

const mockClient = (options = {}, token = null) =>
  createApiClient({ fetch: createMockFetch(options), getToken: () => token });

// Contract examples ---------------------------------------------------------

test("ranked site matches the OpenAPI example", async () => {
  const prediction = await mockClient().getPrediction("159818");
  equal(prediction, fixtures.predictions.ranked);
  equal(prediction.official_category, "Medium");
  equal(prediction.predicted_category, "Medium");
});

test("unranked site keeps a null official category and still has a prediction", async () => {
  const prediction = await mockClient().getPrediction("312749");
  equal(prediction, fixtures.predictions.unranked);
  equal(prediction.official_category, null);
  equal(prediction.predicted_category, "Medium");
  equal(prediction.site.review_reasons, ["no_official_priority"]);
});

test("refreshed scenario returns the ranked_changed example with before/after", async () => {
  const prediction = await mockClient({ scenario: "refreshed" }).getPrediction("159818");
  equal(prediction, fixtures.predictions.ranked_changed);
  equal(prediction.changes[0], { field: "inspection_records", before: "2020-03-10", after: "2026-11-30" });
});

test("valid but unknown ID is site_not_found (404)", async () => {
  const error = await rejects(mockClient().getPrediction("9999999999"), "site_not_found", 404);
  equal(error.message, "Location ID 9999999999 is outside this snapshot.");
});

test("search by prefix returns the catalog example", async () => {
  const page = await mockClient().listSites({ q: "159818" });
  equal(page, fixtures.sitePage);
});

test("empty search is 200 with no items", async () => {
  const page = await mockClient().listSites({ q: "123" });
  equal(page.items, []);
  equal(page.next_offset, null);
});

// Data-shape edge cases -------------------------------------------------------

test("Location IDs stay strings and zero wells differs from unknown", async () => {
  const { items } = await mockClient().exportSites();
  for (const site of items) equal(typeof site.location_id, "string", "location_id type");
  const ranked = items.find((site) => site.location_id === "159818");
  const noPin = items.find((site) => site.location_id === "900001");
  equal(ranked.remaining_wells, 0);
  equal(noPin.remaining_wells, null);
});

test("site without a map pin is searchable and has a null-evidence prediction", async () => {
  const page = await mockClient().listSites({ q: "900001" });
  equal(page.items.length, 1);
  equal(page.items[0].coordinates, null);
  const prediction = await mockClient().getPrediction("900001");
  equal(prediction.evidence, { last_inspection_date: null, inspection_count_3y: null, source_url: null });
});

test("export carries snapshot metadata from the contract", async () => {
  const data = await mockClient().exportSites();
  for (const key of ["snapshot_id", "previous_snapshot_id", "model_version", "gis_as_of", "inspections_as_of"]) {
    equal(data[key], fixtures.export[key], key);
  }
});

// Review queue ----------------------------------------------------------------

test("needs_review queue only has sites with review reasons, sorted High→Low→none then ID", async () => {
  const { items } = await mockClient({ scenario: "refreshed" }).listAllSites({ review: "needs_review" });
  assert(items.length > 0, "queue is empty");
  for (const site of items) assert(site.review_reasons.length > 0, `${site.location_id} has no reason`);
  const order = { High: 0, Medium: 1, Low: 2 };
  for (let i = 1; i < items.length; i += 1) {
    const a = items[i - 1];
    const b = items[i];
    const ra = order[a.predicted_category] ?? 3;
    const rb = order[b.predicted_category] ?? 3;
    assert(ra < rb || (ra === rb && a.location_id < b.location_id), `bad order at ${b.location_id}`);
  }
  equal(items.map((site) => site.location_id), ["159818", "312749", "900002"]);
});

test("paging follows next_offset to the end", async () => {
  const client = mockClient();
  const first = await client.listSites({ limit: 1 });
  equal(first.items.length, 1);
  equal(first.next_offset, 1);
  const all = await client.listAllSites();
  equal(all.items.map((site) => site.location_id), ["159818", "312749", "900001"]);
});

// Validation and errors -------------------------------------------------------

test("client rejects bad input before sending a request", async () => {
  let calls = 0;
  const client = createApiClient({ fetch: async () => { calls += 1; } });
  await rejects(client.getPrediction("12a"), "invalid_request", 400);
  await rejects(client.getPrediction(159818), "invalid_request", 400);
  await rejects(client.getPrediction("1234567890123"), "invalid_request", 400);
  await rejects(client.listSites({ limit: 101 }), "invalid_request", 400);
  await rejects(client.listSites({ offset: -1 }), "invalid_request", 400);
  await rejects(client.listSites({ review: "all" }), "invalid_request", 400);
  equal(calls, 0, "requests sent");
});

test("service unavailable surfaces as 503 service_unavailable", async () => {
  const client = mockClient({ scenario: "unavailable" });
  await rejects(client.checkHealth(), "service_unavailable", 503);
  await rejects(client.exportSites(), "service_unavailable", 503);
});

test("network failure becomes network_error", async () => {
  const client = createApiClient({ fetch: async () => { throw new TypeError("Failed to fetch"); } });
  await rejects(client.exportSites(), "network_error", 0);
});

test("non-JSON error body becomes internal_error", async () => {
  const client = createApiClient({ fetch: async () => new Response("<html>bad gateway</html>", { status: 502 }) });
  await rejects(client.exportSites(), "internal_error", 502);
});

test("live mode uses relative /api/v1 URLs and a configured base", async () => {
  const seen = [];
  const capture = async (url) => {
    seen.push(url);
    return new Response(JSON.stringify(fixtures.sitePage), { status: 200 });
  };
  await createApiClient({ fetch: capture }).listSites({ q: "159818" });
  await createApiClient({ fetch: capture, baseUrl: "http://localhost:8000/" }).listSites({ review: "needs_review" });
  equal(seen, [
    "/api/v1/sites?q=159818&limit=25&offset=0",
    "http://localhost:8000/api/v1/sites?review=needs_review&limit=25&offset=0",
  ]);
});

// Inspections ----------------------------------------------------------------

test("first inspection page matches the OpenAPI example", async () => {
  const page = await mockClient().getInspections("312749", { limit: 2 });
  equal(page, fixtures.inspections);
});

test("inspection pages follow next_offset to the end", async () => {
  const client = mockClient();
  const seen = [];
  let offset = 0;
  let total = null;
  while (offset !== null) {
    const page = await client.getInspections("312749", { limit: 7, offset });
    total = page.total;
    seen.push(...page.items.map((item) => item.document_number));
    offset = page.next_offset;
  }
  equal(seen.length, total);
  equal(new Set(seen).size, total, "pages overlap");
});

test("inspection requests are checked and unknown sites are 404", async () => {
  const client = mockClient();
  await rejects(client.getInspections("159818", { limit: 21 }), "invalid_request", 400);
  await rejects(client.getInspections("abc"), "invalid_request", 400);
  await rejects(client.getInspections("999999999"), "site_not_found", 404);
});

test("prediction carries the inspection summary and official score; inspections agree with it", async () => {
  const prediction = await mockClient().getPrediction("159818");
  equal(prediction.site.official_score, 53);
  const summary = prediction.inspection_summary;
  const page = await mockClient().getInspections("159818");
  equal(page.total, summary.inspection_count);
  equal(page.items[0].inspection_date, summary.last_inspection_date);
  equal(page.items.at(-1).inspection_date, summary.first_inspection_date);
});

test("a site without inspection data has an empty history", async () => {
  const page = await mockClient().getInspections("900001");
  equal(page, { location_id: "900001", snapshot_id: fixtures.export.snapshot_id, total: 0, items: [], next_offset: null });
});

// Operator jobs ---------------------------------------------------------------

test("admin routes need an operator token", async () => {
  await rejects(mockClient().startRefresh(), "authentication_required", 401);
  await rejects(mockClient({}, "wrong").startRefresh(), "authentication_required", 401);
  // A viewer's Basic credentials on an admin route are refused with 403.
  const response = await createMockFetch()("/api/v1/admin/session", { headers: { Authorization: "Basic dmlld2VyOng=" } });
  equal(response.status, 403);
  equal((await response.json()).error.code, "operator_required");
});

test("operator sign-in: wrong password, throttle, session and sign-out", async () => {
  let token = null;
  const transport = createMockFetch();
  let unauthorized = 0;
  const client = createApiClient({ fetch: transport, getToken: () => token, onUnauthorized: () => { unauthorized += 1; } });

  await rejects(client.login("", ""), "invalid_request", 400);
  const wrong = await rejects(client.login("demo", "nope"), "authentication_required", 401);
  equal(wrong.message, "Wrong username or password.");
  equal(unauthorized, 0, "a failed sign-in is not an expired session");

  const signedIn = await client.login("demo", "demo-password");
  equal(signedIn.token_type, "Bearer");
  equal(signedIn.username, "demo");
  assert(signedIn.expires_at > Date.now() / 1000, "token already expired");
  token = signedIn.token;

  const session = await client.getSession();
  equal(session, { username: "demo", role: "operator", expires_at: signedIn.expires_at });
  equal(await client.logout(), { status: "signed_out" });
  await rejects(client.getSession(), "authentication_required", 401);
  equal(unauthorized, 1, "401 on an admin route calls onUnauthorized");

  const throttled = mockClient();
  for (let i = 0; i < 5; i += 1) await rejects(throttled.login("demo", "wrong"), "authentication_required", 401);
  await rejects(throttled.login("demo", "demo-password"), "too_many_attempts", 429);
});

test("login sends JSON with a Content-Type header", async () => {
  let seen = null;
  const capture = async (url, init) => {
    seen = { url, method: init.method, type: init.headers["Content-Type"], body: JSON.parse(init.body) };
    return new Response(JSON.stringify(fixtures.login), { status: 200 });
  };
  equal(await createApiClient({ fetch: capture }).login(" admin1 ", "pw"), fixtures.login);
  equal(seen, { url: "/api/v1/admin/login", method: "POST", type: "application/json", body: { username: "admin1", password: "pw" } });
});

test("restore runs as a job, has no counts, and returns to the baseline snapshot", async () => {
  const client = mockClient({}, "mock-operator");
  await client.pollJob((await client.startRefresh()).job_id, { intervalMs: 0 });
  equal((await client.exportSites()).snapshot_id, fixtures.predictions.ranked_changed.snapshot_id);
  const accepted = await client.restoreBaseline();
  equal(accepted.statusUrl, `/api/v1/admin/jobs/${accepted.job_id}`);
  const job = await client.pollJob(accepted.job_id, { intervalMs: 0 });
  equal(job.status, "succeeded");
  equal(job.counts, null);
  equal(job.snapshot_id, fixtures.export.snapshot_id);
  equal((await client.exportSites()).snapshot_id, fixtures.export.snapshot_id);
});

test("refresh runs queued → running stages → succeeded and publishes a new snapshot", async () => {
  const client = mockClient({}, "mock-operator");
  const accepted = await client.startRefresh();
  equal(accepted.status, "queued");
  equal(accepted.statusUrl, `/api/v1/admin/jobs/${accepted.job_id}`);
  await rejects(client.startRefresh(), "import_in_progress", 409);

  const updates = [];
  const job = await client.pollJob(accepted.job_id, { intervalMs: 0, onUpdate: (j) => updates.push(j.status + ":" + j.stage) });
  equal(job.status, "succeeded");
  equal(job.counts, fixtures.jobs.published.counts);
  equal(updates[0], "queued:null");
  assert(updates.includes("running:building_features"), "missing building_features stage");

  const after = await client.exportSites();
  equal(after.snapshot_id, fixtures.predictions.ranked_changed.snapshot_id);
});

test("job examples from the contract are served by fixed IDs", async () => {
  const client = mockClient({}, "mock-operator");
  equal(await client.getJob("import-example-running"), fixtures.jobs.running);
  equal(await client.getJob("import-example"), fixtures.jobs.published);
  equal(await client.getJob("import-example-failed"), fixtures.jobs.failed);
  await rejects(client.getJob("nope"), "job_not_found", 404);
});

test("upload validates field combinations before sending", async () => {
  const client = mockClient({}, "mock-operator");
  const zip = new Blob(["PK"], { type: "application/zip" });
  await rejects(client.uploadSources({}), "invalid_request");
  await rejects(client.uploadSources({ owpZip: zip, gisAsOf: "2026-12-01" }), "invalid_request");
  await rejects(client.uploadSources({ inspectionsZip: zip, inspectionsAsOf: "12/01/2026" }), "invalid_request");
});

test("failed upload reports the error and keeps the active snapshot", async () => {
  const client = mockClient({}, "mock-operator");
  const before = await client.exportSites();
  const accepted = await client.uploadSources({ inspectionsZip: new Blob([]), inspectionsAsOf: "2026-12-01" });
  const job = await client.pollJob(accepted.job_id, { intervalMs: 0 });
  equal(job.status, "failed");
  equal(job.error, fixtures.jobs.failed.error);
  equal((await client.exportSites()).snapshot_id, before.snapshot_id);
  // A finished job no longer blocks the next import.
  const next = await client.startRefresh();
  equal(next.status, "queued");
});

// Colorado snapshot -----------------------------------------------------------

const loadColorado = () => fetch("../data/colorado_gis_2026_11_08.json").then((r) => r.json());

test("Colorado snapshot has the full November cohort", async () => {
  const client = mockClient({ scenario: "colorado", loadColorado });
  const data = await client.exportSites();
  equal(data.snapshot_id, "gis_2026_11_08");
  equal(data.items.length, 2263);
  equal(data.items.filter((site) => site.coordinates).length, 2066);
  equal(data.items.filter((site) => site.official_category === null).length, 13);
  const queue = await client.listAllSites({ review: "needs_review" });
  equal(queue.items.length, 13);
});

test("Colorado snapshot reproduces the OpenAPI ranked and unranked examples", async () => {
  const client = mockClient({ scenario: "colorado", loadColorado });
  equal(await client.getPrediction("159818"), fixtures.predictions.ranked);
  equal(await client.getPrediction("312749"), fixtures.predictions.unranked);
  await rejects(client.getPrediction("9999999999"), "site_not_found", 404);
});

test("Colorado snapshot carries site names and well APIs", async () => {
  const prediction = await mockClient({ scenario: "colorado", loadColorado }).getPrediction("159818");
  const { site } = prediction;
  equal([site.site_name, site.county, site.state, site.well_apis], ["WRS A 1", "Rio Blanco", "Colorado", ["05-103-40674"]]);
  equal(prediction.wells, [{ api: "05-103-40674", well_name: "WRS A 1 (OWP)", operator: null, status: "PA" }]);
});

test("Colorado data that fails to load becomes service_unavailable", async () => {
  const client = mockClient({ scenario: "colorado", loadColorado: () => Promise.reject(new Error("404")) });
  await rejects(client.exportSites(), "service_unavailable", 503);
});

// Display rules ---------------------------------------------------------------

test("zero wells shows 0; unknown wells shows Unknown", () => {
  equal(formatWells(0), "0");
  const unknown = formatWells(null);
  equal(unknown.textContent, "Unknown");
  equal(unknown.className, "unknown");
});

test("official and model badges are visually distinct, including when empty", () => {
  const official = categoryBadge("High", "official");
  const model = categoryBadge("High", "model");
  assert(official.className.includes("official") && model.className.includes("model"), "missing kind class");
  assert(model.textContent.startsWith("Model"), "model badge is not labeled");
  equal(categoryBadge(null, "official").textContent, "Not published");
  equal(categoryBadge(null, "model").textContent, "No prediction");
});

test("API text is rendered as text, never as HTML", () => {
  const node = h("p", {}, "<img src=x onerror=alert(1)>");
  equal(node.children.length, 0, "element children");
  equal(node.textContent, "<img src=x onerror=alert(1)>");
});

test("chart summary counts nulls separately from categories", async () => {
  const { items } = await mockClient().exportSites();
  const s = summarize(items);
  equal(s.total, 3);
  equal(s.pinned, 2);
  equal(s.byOfficial.get(null), 1);
  equal(s.agreement.get("null|Medium"), 1);
  equal(s.reasons.get("no_official_priority"), 1);
  equal([0, 1, 3, 6, null].map(wellBucket), ["0", "1", "2–5", "6+", "Unknown"]);
});

// Runner ----------------------------------------------------------------------

export async function run(output) {
  const results = [];
  for (const { name, fn } of tests) {
    try {
      await fn();
      results.push({ name, ok: true });
    } catch (error) {
      results.push({ name, ok: false, error: error.message });
    }
  }
  const failed = results.filter((r) => !r.ok).length;
  output.innerHTML = results
    .map((r) => `<li class="${r.ok ? "pass" : "fail"}">${r.ok ? "✓" : "✗"} ${r.name}${r.ok ? "" : ` — ${r.error}`}</li>`)
    .join("");
  document.title = failed ? `FAIL ${failed}/${results.length}` : `PASS ${results.length}/${results.length}`;
  window.testResults = { passed: results.length - failed, failed, results };
  return window.testResults;
}
