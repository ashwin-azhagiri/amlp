// Picks mock or live data from the page URL, so one build runs both ways.
//
//   ?api=mock                 (default) in-browser mock built from docs/openapi.json
//   ?api=mock&scenario=refreshed|unavailable
//   ?api=live                 same-origin service at /api/v1
//   ?api=live&apiBase=http://localhost:8000   separate development server
//
// The operator token lives in memory only, never in localStorage or the URL.

import { createApiClient } from "./client.js";
import { createMockFetch } from "./mock.js";

export { ApiError, isValidLocationId } from "./client.js";

let operatorToken = null;

export function setOperatorToken(token) {
  operatorToken = token || null;
}

export function createClientFromUrl(href = globalThis.location?.href ?? "http://localhost/") {
  const params = new URL(href).searchParams;
  const getToken = () => operatorToken;

  if (params.get("api") === "live") {
    return { mode: "live", client: createApiClient({ baseUrl: params.get("apiBase") ?? "", getToken }) };
  }

  const scenario = params.get("scenario") ?? "baseline";
  const latencyMs = Number(params.get("latency") ?? 300);
  return {
    mode: "mock",
    scenario,
    client: createApiClient({ fetch: createMockFetch({ scenario, latencyMs }), getToken }),
  };
}
