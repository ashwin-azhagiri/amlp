// The single API client for the review UI. Every view gets data through this
// module, so mocks and the live service share one code path and data shape.
// Contract: API.md and docs/openapi.json.

export const LOCATION_ID_PATTERN = /^[0-9]{1,12}$/;
const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
const TERMINAL_JOB_STATUSES = new Set(["succeeded", "failed"]);

/** An error response from the API, or a request the client refused to send. */
export class ApiError extends Error {
  /**
   * @param {number} status HTTP status, or 0 when the service was unreachable.
   * @param {string} code Machine-readable code. Branch on this, not on message.
   * @param {string} message Human-readable text that is safe to display.
   */
  constructor(status, code, message) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

const invalid = (message) => new ApiError(400, "invalid_request", message);

export function isValidLocationId(value) {
  return typeof value === "string" && LOCATION_ID_PATTERN.test(value);
}

function checkInteger(value, name, min, max) {
  if (!Number.isInteger(value) || value < min || value > max) {
    throw invalid(`${name} must be a whole number from ${min} to ${max}.`);
  }
}

/**
 * @param {object} [options]
 * @param {string} [options.baseUrl] Origin or prefix for the service. Empty means same origin (relative /api/v1 URLs).
 * @param {typeof fetch} [options.fetch] Transport. Pass createMockFetch() to use mocks.
 * @param {() => (string|null)} [options.getToken] Returns the operator bearer token for admin routes.
 * @param {() => void} [options.onUnauthorized] Called when an admin route answers 401 (token missing, expired or signed out).
 */
export function createApiClient({ baseUrl = "", fetch: transport, getToken = () => null, onUnauthorized } = {}) {
  const send = transport ?? ((...args) => globalThis.fetch(...args));
  const root = baseUrl.replace(/\/+$/, "");

  async function request(path, { method = "GET", query, body, json, operator = false, signal } = {}) {
    let url = `${root}${path}`;
    if (query) {
      const params = new URLSearchParams();
      for (const [key, value] of Object.entries(query)) {
        if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
      }
      const text = params.toString();
      if (text) url += `?${text}`;
    }

    const headers = { Accept: "application/json" };
    if (json !== undefined) {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(json);
    }
    if (operator) {
      const token = getToken();
      if (token) headers.Authorization = `Bearer ${token}`;
    }

    let response;
    try {
      response = await send(url, { method, headers, body, signal });
    } catch (cause) {
      if (cause?.name === "AbortError") throw cause;
      throw new ApiError(0, "network_error", "Could not reach the review service. Check your connection and try again.");
    }

    let payload = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }

    if (!response.ok) {
      if (operator && response.status === 401) onUnauthorized?.();
      const detail = payload?.error;
      if (detail?.code && detail?.message) throw new ApiError(response.status, detail.code, detail.message);
      throw new ApiError(response.status, "internal_error", "The request could not be completed.");
    }
    if (payload === null) throw new ApiError(response.status, "internal_error", "The service returned an unreadable response.");
    return { payload, response };
  }

  /**
   * One page of the catalog or review queue.
   * @param {object} [params]
   * @param {string} [params.q] Location ID prefix.
   * @param {"needs_review"|"changed"} [params.review]
   * @param {number} [params.limit] 1–100, default 25.
   * @param {number} [params.offset] Default 0.
   */
  async function listSites({ q, review, limit = 25, offset = 0, signal } = {}) {
    if (q !== undefined && q !== null && q !== "" && !isValidLocationId(q)) {
      throw invalid("Enter a Location ID of 1 to 12 digits.");
    }
    if (review !== undefined && review !== null && review !== "needs_review" && review !== "changed") {
      throw invalid("Unknown review filter.");
    }
    checkInteger(limit, "limit", 1, 100);
    checkInteger(offset, "offset", 0, 100000);
    const { payload } = await request("/api/v1/sites", { query: { q, review, limit, offset }, signal });
    return payload;
  }

  /**
   * Every page of a search, following next_offset until it is null. Restarts
   * once if the snapshot changes while paging, so items come from one snapshot.
   */
  async function listAllSites({ q, review, signal } = {}) {
    for (let attempt = 0; attempt < 2; attempt += 1) {
      const items = [];
      let snapshotId = null;
      let offset = 0;
      let consistent = true;
      while (offset !== null) {
        const page = await listSites({ q, review, limit: 100, offset, signal });
        if (snapshotId === null) snapshotId = page.snapshot_id;
        if (page.snapshot_id !== snapshotId) {
          consistent = false;
          break;
        }
        items.push(...page.items);
        offset = page.next_offset;
      }
      if (consistent) return { snapshot_id: snapshotId, items };
    }
    throw new ApiError(409, "snapshot_changed", "The data was updated while loading. Reload to see the latest snapshot.");
  }

  /** Official category, model suggestion, evidence and changes for one site. */
  async function getPrediction(locationId, { signal } = {}) {
    if (!isValidLocationId(locationId)) throw invalid("Enter a Location ID of 1 to 12 digits.");
    const { payload } = await request(`/api/v1/sites/${encodeURIComponent(locationId)}/prediction`, { signal });
    return payload;
  }

  /**
   * One page of a site's ECMC inspection history, newest first.
   * @param {string} locationId
   * @param {object} [params]
   * @param {number} [params.limit] 1–20, default 10.
   * @param {number} [params.offset] Default 0.
   */
  async function getInspections(locationId, { limit = 10, offset = 0, signal } = {}) {
    if (!isValidLocationId(locationId)) throw invalid("Enter a Location ID of 1 to 12 digits.");
    checkInteger(limit, "limit", 1, 20);
    checkInteger(offset, "offset", 0, 100000);
    const { payload } = await request(`/api/v1/sites/${encodeURIComponent(locationId)}/inspections`, {
      query: { limit, offset },
      signal,
    });
    return payload;
  }

  /** Full public site summary list for maps, charts and filters. */
  async function exportSites({ signal } = {}) {
    const { payload } = await request("/api/v1/sites/export", { signal });
    return payload;
  }

  /** Resolves when the service is ready; throws ApiError 503 while it is not. */
  async function checkHealth({ signal } = {}) {
    const { payload } = await request("/healthz", { signal });
    return payload;
  }

  function accepted({ payload, response }) {
    return { ...payload, statusUrl: response.headers.get("Location") };
  }

  /**
   * Operator sign-in. Resolves with { token, token_type, username, expires_at };
   * the caller stores the token (see setOperatorSession in index.js).
   */
  async function login(username, password, { signal } = {}) {
    if (typeof username !== "string" || !username.trim() || typeof password !== "string" || !password) {
      throw invalid("Enter your username and password.");
    }
    const { payload } = await request("/api/v1/admin/login", { method: "POST", json: { username: username.trim(), password }, signal });
    return payload;
  }

  /** Operator: end the current token on the server. */
  async function logout({ signal } = {}) {
    const { payload } = await request("/api/v1/admin/logout", { method: "POST", operator: true, signal });
    return payload;
  }

  /** Operator: who the token belongs to and when it expires. Throws 401 when it is no longer valid. */
  async function getSession({ signal } = {}) {
    const { payload } = await request("/api/v1/admin/session", { operator: true, signal });
    return payload;
  }

  /** Operator: queue a job that republishes the November baseline. */
  async function restoreBaseline({ signal } = {}) {
    return accepted(await request("/api/v1/admin/restore", { method: "POST", operator: true, signal }));
  }

  /** Operator: start an import from ECMC. The server answers 503 for this route; use uploadSources. */
  async function startRefresh({ signal } = {}) {
    return accepted(await request("/api/v1/admin/refresh", { method: "POST", operator: true, signal }));
  }

  /**
   * Operator: upload source exports. The server accepts the GIS pair with its
   * date and answers 400 for inspection fields.
   * @param {object} files
   * @param {Blob} [files.owpZip]
   * @param {Blob} [files.wellsZip]
   * @param {string} [files.gisAsOf] YYYY-MM-DD
   * @param {Blob} [files.inspectionsZip]
   * @param {string} [files.inspectionsAsOf] YYYY-MM-DD
   */
  async function uploadSources({ owpZip, wellsZip, gisAsOf, inspectionsZip, inspectionsAsOf, signal } = {}) {
    const gisParts = [owpZip, wellsZip, gisAsOf].filter(Boolean).length;
    const inspectionParts = [inspectionsZip, inspectionsAsOf].filter(Boolean).length;
    if (gisParts !== 0 && gisParts !== 3) {
      throw invalid("Upload both GIS archives (sites and wells) with their as-of date.");
    }
    if (inspectionParts !== 0 && inspectionParts !== 2) {
      throw invalid("Upload the inspection archive with its as-of date.");
    }
    if (gisParts === 0 && inspectionParts === 0) {
      throw invalid("Choose the GIS pair, the inspection extract, or both.");
    }
    for (const date of [gisAsOf, inspectionsAsOf]) {
      if (date && !DATE_PATTERN.test(date)) throw invalid("Dates must use YYYY-MM-DD.");
    }

    const form = new FormData();
    if (gisParts) {
      form.append("owp_zip", owpZip);
      form.append("wells_zip", wellsZip);
      form.append("gis_as_of", gisAsOf);
    }
    if (inspectionParts) {
      form.append("inspections_zip", inspectionsZip);
      form.append("inspections_as_of", inspectionsAsOf);
    }
    return accepted(await request("/api/v1/admin/uploads", { method: "POST", body: form, operator: true, signal }));
  }

  /** Operator: current status of an import job. */
  async function getJob(jobId, { signal } = {}) {
    if (typeof jobId !== "string" || jobId.length === 0) throw invalid("Missing job ID.");
    const { payload } = await request(`/api/v1/admin/jobs/${encodeURIComponent(jobId)}`, { operator: true, signal });
    return payload;
  }

  /**
   * Operator: poll a job until it succeeds or fails. Calls onUpdate with each
   * status. Resolves with the final job; a failed job resolves, not throws.
   */
  async function pollJob(jobId, { intervalMs = 1000, onUpdate, signal } = {}) {
    for (;;) {
      const job = await getJob(jobId, { signal });
      onUpdate?.(job);
      if (TERMINAL_JOB_STATUSES.has(job.status)) return job;
      await new Promise((resolve, reject) => {
        const timer = setTimeout(resolve, intervalMs);
        signal?.addEventListener(
          "abort",
          () => {
            clearTimeout(timer);
            reject(new DOMException("The operation was aborted.", "AbortError"));
          },
          { once: true },
        );
      });
    }
  }

  return {
    listSites,
    listAllSites,
    getPrediction,
    getInspections,
    exportSites,
    checkHealth,
    login,
    logout,
    getSession,
    restoreBaseline,
    startRefresh,
    uploadSources,
    getJob,
    pollJob,
  };
}
