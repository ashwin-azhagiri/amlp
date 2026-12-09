// Picks mock or live data from the page URL, so one build runs both ways.
//
//   (none)                    Colorado November snapshot, 2,263 sites (data/colorado_gis_2026_11_08.json)
//   ?scenario=baseline        only the OpenAPI example sites, plus one synthetic no-pin site
//   ?scenario=refreshed       illustrative refresh from the OpenAPI examples
//   ?scenario=unavailable     every call returns 503
//   ?api=live                 same-origin service at /api/v1
//   ?api=live&apiBase=http://localhost:8000   separate development server
//
// The operator token lives in memory only, never in localStorage or the URL.

import { createApiClient } from "./client.js";
import { createMockFetch } from "./mock.js";

export { ApiError, isValidLocationId } from "./client.js";

const COLORADO_DATA_URL = new URL("../../data/colorado_gis_2026_11_08.json", import.meta.url);

let operatorToken = null;

export function setOperatorToken(token) {
  operatorToken = token || null;
}

async function loadColorado() {
  const response = await fetch(COLORADO_DATA_URL);
  if (!response.ok) throw new Error(`Colorado data: HTTP ${response.status}`);
  return response.json();
}

export function createClientFromUrl(href = globalThis.location?.href ?? "http://localhost/") {
  const params = new URL(href).searchParams;
  const getToken = () => operatorToken;

  if (params.get("api") === "live") {
    return { mode: "live", client: createApiClient({ baseUrl: params.get("apiBase") ?? "", getToken }) };
  }

  const scenario = params.get("scenario") ?? "colorado";
  const latencyMs = Number(params.get("latency") ?? 0);
  return {
    mode: "mock",
    scenario,
    client: createApiClient({ fetch: createMockFetch({ scenario, latencyMs, loadColorado }), getToken }),
  };
}
