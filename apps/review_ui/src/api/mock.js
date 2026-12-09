// In-browser mock of the v1 API in API.md, built on the OpenAPI examples.
//
// createMockFetch() returns a function with the same signature as window.fetch.
// The API client never knows whether it is talking to this mock or the real
// service, so views built against the mock keep working when the server lands.

import fixtures from "./fixtures.js";

const LOCATION_ID = /^[0-9]{1,12}$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const CATEGORY_ORDER = { High: 0, Medium: 1, Low: 2 };
const JOB_STAGES = ["fetching", "validating", "building_features", "scoring", "publishing"];
const UPLOAD_LIMIT_BYTES = 50 * 1024 * 1024;
// Fixed job IDs that return the OpenAPI job examples unchanged.
const FIXTURE_JOB_IDS = {
  "import-example": "published",
  "import-example-running": "running",
  "import-example-failed": "failed",
};

const clone = (value) => structuredClone(value);

// Mock-only sites for cases the contract examples do not cover. IDs in the
// 9000xx range are synthetic and do not exist in the ECMC inventory.
export const SYNTHETIC_SITES = {
  // Known site whose GIS points are ambiguous and whose well count is unknown.
  noPin: {
    location_id: "900001",
    remaining_wells: null,
    coordinates: null,
    official_category: "High",
    predicted_category: "High",
    change_status: "no_comparison",
    review_reasons: [],
    site_name: null,
    county: null,
    state: "Colorado",
    well_apis: [],
  },
  // Site that appears only after a refresh, with no official priority yet.
  newSite: {
    location_id: "900002",
    remaining_wells: 2,
    coordinates: { latitude: 39.55, longitude: -104.85 },
    official_category: null,
    predicted_category: "Low",
    change_status: "new",
    review_reasons: ["no_official_priority", "new_site"],
    site_name: null,
    county: null,
    state: "Colorado",
    well_apis: [],
  },
};

const SCENARIOS = {
  // November baseline: the published examples plus a site without a map pin.
  baseline() {
    const meta = fixtures.export;
    const predictions = {
      [fixtures.predictions.ranked.site.location_id]: fixtures.predictions.ranked,
      [fixtures.predictions.unranked.site.location_id]: fixtures.predictions.unranked,
    };
    return buildSnapshot(meta, [...meta.items, SYNTHETIC_SITES.noPin], predictions);
  },
  // Illustrative refresh: 159818 changed and a new unranked site arrived.
  refreshed() {
    const changed = fixtures.predictions.ranked_changed;
    const meta = {
      ...fixtures.export,
      snapshot_id: changed.snapshot_id,
      previous_snapshot_id: changed.previous_snapshot_id,
    };
    const items = fixtures.export.items.map((site) =>
      site.location_id === changed.site.location_id ? changed.site : site,
    );
    const predictions = {
      [changed.site.location_id]: changed,
      [fixtures.predictions.unranked.site.location_id]: {
        ...fixtures.predictions.unranked,
        snapshot_id: changed.snapshot_id,
        previous_snapshot_id: changed.previous_snapshot_id,
      },
    };
    return buildSnapshot(meta, [...items, SYNTHETIC_SITES.noPin, SYNTHETIC_SITES.newSite], predictions);
  },
};

/**
 * Real Colorado November snapshot (2,263 sites) from
 * data/colorado_gis_2026_11_08.json, built by tools/build_colorado_snapshot.py.
 * @param {{export: object, evidence: Record<string, object>}} dataset
 */
function coloradoSnapshot(dataset) {
  const { items, ...meta } = dataset.export;
  return buildSnapshot(meta, items, {}, dataset.evidence, dataset.wells);
}

function buildSnapshot(meta, items, predictions, evidence = {}, wells = null) {
  const byId = new Map(items.map((site) => [site.location_id, site]));
  return { meta, items, byId, predictions, evidence, wells };
}

const UNKNOWN_EVIDENCE = { last_inspection_date: null, inspection_count_3y: null, source_url: null };

function predictionFor(snapshot, site) {
  if (snapshot.predictions[site.location_id]) return snapshot.predictions[site.location_id];
  // Built from the site summary; synthetic sites have every evidence field unknown.
  return {
    site,
    snapshot_id: snapshot.meta.snapshot_id,
    model_version: snapshot.meta.model_version,
    predicted_category: site.predicted_category,
    official_category: site.official_category,
    evidence: snapshot.evidence[site.location_id] ?? UNKNOWN_EVIDENCE,
    wells: snapshot.wells?.[site.location_id] ?? [],
    changes: [],
    previous_snapshot_id: snapshot.meta.previous_snapshot_id,
  };
}

function compareLocationIds(a, b) {
  return a.location_id < b.location_id ? -1 : a.location_id > b.location_id ? 1 : 0;
}

function compareQueue(a, b) {
  const rank = (site) => CATEGORY_ORDER[site.predicted_category] ?? 3;
  return rank(a) - rank(b) || compareLocationIds(a, b);
}

function json(status, body, headers = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

function error(status, code, message) {
  const fixture = fixtures.errors[code];
  return json(status, { error: { code, message: message ?? fixture.error.message } });
}

function parseInteger(raw, fallback, min, max) {
  if (raw === null) return fallback;
  if (!/^\d+$/.test(raw)) return NaN;
  const value = Number(raw);
  return value >= min && value <= max ? value : NaN;
}

/**
 * @param {object} [options]
 * @param {"baseline"|"refreshed"|"unavailable"|"colorado"} [options.scenario]
 *   "colorado" serves the full November snapshot from options.loadColorado.
 * @param {() => Promise<object>} [options.loadColorado] Loads the Colorado snapshot JSON.
 * @param {string} [options.operatorToken] Bearer token the mock accepts for admin routes.
 * @param {number} [options.latencyMs] Artificial delay, to exercise loading states.
 */
export function createMockFetch({ scenario = "baseline", operatorToken = "mock-operator", latencyMs = 0, loadColorado } = {}) {
  const unavailable = scenario === "unavailable";
  let snapshot = null;
  let ready;
  if (scenario === "colorado") {
    if (!loadColorado) throw new Error("The colorado scenario needs loadColorado");
    ready = Promise.resolve()
      .then(loadColorado)
      .then((dataset) => {
        snapshot = coloradoSnapshot(dataset);
      });
  } else {
    snapshot = SCENARIOS[unavailable ? "baseline" : scenario]?.();
    if (!snapshot) throw new Error(`Unknown mock scenario: ${scenario}`);
    ready = Promise.resolve();
  }

  const jobs = new Map();
  let jobCounter = 0;

  function activeJob() {
    for (const job of jobs.values()) if (!job.done) return job;
    return null;
  }

  function jobView(job) {
    if (job.outcome === "failed" && job.polls >= 2) {
      return { ...clone(fixtures.jobs.failed), job_id: job.id };
    }
    if (job.polls === 0) {
      return { job_id: job.id, status: "queued", stage: null, snapshot_id: null, counts: null, error: null };
    }
    if (job.polls <= JOB_STAGES.length) {
      const stages = job.kind === "upload" ? JOB_STAGES.slice(1) : JOB_STAGES;
      const stage = stages[Math.min(job.polls - 1, stages.length - 1)];
      return { job_id: job.id, status: "running", stage, snapshot_id: null, counts: null, error: null };
    }
    return { ...clone(fixtures.jobs.published), job_id: job.id };
  }

  function startJob(kind, outcome) {
    if (activeJob()) return error(409, "import_in_progress");
    jobCounter += 1;
    const job = { id: `mock-import-${jobCounter}`, kind, outcome, polls: 0 };
    jobs.set(job.id, job);
    const location = `/api/v1/admin/jobs/${job.id}`;
    return json(202, { ...clone(fixtures.importAccepted), job_id: job.id }, { Location: location });
  }

  function requireOperator(init) {
    const header = new Headers(init?.headers).get("Authorization");
    if (!header) return error(401, "authentication_required");
    if (header !== `Bearer ${operatorToken}`) return error(403, "operator_required");
    return null;
  }

  function validateUpload(form) {
    if (!(form instanceof FormData)) return { status: 400 };
    const has = (name) => form.get(name) !== null && form.get(name) !== "";
    const gis = ["owp_zip", "wells_zip", "gis_as_of"].filter(has);
    const inspections = ["inspections_zip", "inspections_as_of"].filter(has);
    const gisOk = gis.length === 3;
    const inspectionsOk = inspections.length === 2;
    if ((gis.length && !gisOk) || (inspections.length && !inspectionsOk) || (!gisOk && !inspectionsOk)) {
      return { status: 400 };
    }
    for (const name of ["gis_as_of", "inspections_as_of"]) {
      if (has(name) && !DATE.test(form.get(name))) return { status: 400 };
    }
    let total = 0;
    let anyEmpty = false;
    for (const name of ["owp_zip", "wells_zip", "inspections_zip"]) {
      const file = form.get(name);
      if (file instanceof Blob) {
        total += file.size;
        if (file.size === 0) anyEmpty = true;
      }
    }
    if (total > UPLOAD_LIMIT_BYTES) return { status: 413 };
    // Empty archives pass the request checks but fail source validation.
    return { status: 202, outcome: anyEmpty ? "failed" : "succeeded" };
  }

  function route(method, url, init) {
    const path = url.pathname.replace(/\/+$/, "");

    if (path.endsWith("/healthz") && method === "GET") {
      return unavailable ? error(503, "service_unavailable") : json(200, clone(fixtures.health));
    }
    const apiIndex = path.indexOf("/api/v1/");
    if (apiIndex === -1) return error(404, "site_not_found", "Unknown route.");
    const apiPath = path.slice(apiIndex + "/api/v1".length);

    if (unavailable) return error(503, "service_unavailable");

    if (apiPath === "/sites" && method === "GET") {
      const params = url.searchParams;
      const q = params.get("q");
      const review = params.get("review");
      const limit = parseInteger(params.get("limit"), 25, 1, 100);
      const offset = parseInteger(params.get("offset"), 0, 0, 100000);
      if ((q !== null && !LOCATION_ID.test(q)) || Number.isNaN(limit) || Number.isNaN(offset)) {
        return error(400, "invalid_request");
      }
      if (review !== null && review !== "needs_review" && review !== "changed") {
        return error(400, "invalid_request");
      }
      let items = snapshot.items;
      if (q !== null) items = items.filter((site) => site.location_id.startsWith(q));
      if (review === "needs_review") items = items.filter((site) => site.review_reasons.length > 0);
      if (review === "changed") items = items.filter((site) => site.change_status === "new" || site.change_status === "changed");
      items = [...items].sort(review ? compareQueue : compareLocationIds);
      const page = items.slice(offset, offset + limit);
      const nextOffset = offset + limit < items.length ? offset + limit : null;
      return json(200, { snapshot_id: snapshot.meta.snapshot_id, items: clone(page), next_offset: nextOffset });
    }

    if (apiPath === "/sites/export" && method === "GET") {
      return json(200, { ...clone(snapshot.meta), items: clone(snapshot.items) });
    }

    const prediction = apiPath.match(/^\/sites\/([^/]+)\/prediction$/);
    if (prediction && method === "GET") {
      const id = decodeURIComponent(prediction[1]);
      if (!LOCATION_ID.test(id)) return error(400, "invalid_request");
      const site = snapshot.byId.get(id);
      if (!site) return error(404, "site_not_found", `Location ID ${id} is outside this snapshot.`);
      return json(200, clone(predictionFor(snapshot, site)));
    }

    if (apiPath.startsWith("/admin/")) {
      const denied = requireOperator(init);
      if (denied) return denied;

      if (apiPath === "/admin/refresh" && method === "POST") return startJob("refresh", "succeeded");

      if (apiPath === "/admin/uploads" && method === "POST") {
        const check = validateUpload(init?.body);
        if (check.status === 400) return error(400, "invalid_request", "Upload the GIS pair with its date, the inspection extract with its date, or both.");
        if (check.status === 413) return error(413, "upload_too_large");
        return startJob("upload", check.outcome);
      }

      const jobMatch = apiPath.match(/^\/admin\/jobs\/([^/]+)$/);
      if (jobMatch && method === "GET") {
        const id = decodeURIComponent(jobMatch[1]);
        if (FIXTURE_JOB_IDS[id]) return json(200, clone(fixtures.jobs[FIXTURE_JOB_IDS[id]]));
        const job = jobs.get(id);
        if (!job) return error(404, "job_not_found");
        const view = jobView(job);
        job.polls += 1;
        if (view.status === "succeeded" || view.status === "failed") {
          // Publishing switches readers to the refreshed snapshot; a failed
          // import leaves the active snapshot in place.
          // The Colorado data has no refreshed version yet, so it stays as is.
          if (!job.done && view.status === "succeeded" && scenario !== "colorado") snapshot = SCENARIOS.refreshed();
          job.done = true;
        }
        return json(200, view);
      }
    }

    return error(404, "site_not_found", "Unknown route.");
  }

  return async function mockFetch(input, init = {}) {
    const url = new URL(typeof input === "string" ? input : input.url, "http://mock.local");
    const method = (init.method ?? "GET").toUpperCase();
    if (latencyMs > 0) await new Promise((resolve) => setTimeout(resolve, latencyMs));
    if (init.signal?.aborted) throw new DOMException("The operation was aborted.", "AbortError");
    try {
      await ready;
    } catch {
      return error(503, "service_unavailable", "The Colorado demo data could not be loaded.");
    }
    return route(method, url, init);
  };
}
