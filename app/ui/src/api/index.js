// Picks mock or live data from the page URL, so the same files run both ways.
//
//   (none)                    Colorado November snapshot, 2,263 sites (data/colorado_gis_2026_11_08.json)
//   ?scenario=baseline        only the OpenAPI example sites, plus one synthetic no-pin site
//   ?scenario=refreshed       illustrative refresh from the OpenAPI examples
//   ?scenario=unavailable     every call returns 503
//   ?api=live                 same-origin service at /api/v1 (the default when the server serves this page)
//   ?api=mock                 the bundled data even when the server serves this page
//   ?api=live&apiBase=http://localhost:8000   separate development server
//
// The operator token lives in memory only, never in localStorage or the URL.
// Reloading the page signs the operator out of this tab; the token itself
// stays valid on the server until it expires or the operator signs out.

import { createApiClient } from "./client.js";
import { createMockFetch } from "./mock.js";

export { ApiError, isValidLocationId } from "./client.js";

const COLORADO_DATA_URL = new URL("../../data/colorado_gis_2026_11_08.json", import.meta.url);

let operatorToken = null;
let operatorSession = null;
const sessionListeners = new Set();

export function setOperatorToken(token) {
  operatorToken = token || null;
  if (!operatorToken) setOperatorSession(null);
}

/**
 * Store (or clear, with null) the signed-in operator from a login response:
 * { token, username, expires_at }. Listeners hear every change.
 */
export function setOperatorSession(session) {
  operatorSession = session?.token ? { username: session.username, expires_at: session.expires_at } : null;
  operatorToken = session?.token ?? null;
  for (const listener of sessionListeners) listener(operatorSession);
}

/** The current operator bearer token, or null. */
export function getOperatorToken() {
  return getOperatorSession() ? operatorToken : null;
}

/** The signed-in operator ({ username, expires_at }) or null. */
export function getOperatorSession() {
  if (operatorSession && operatorSession.expires_at * 1000 <= Date.now()) setOperatorSession(null);
  return operatorSession;
}

/** Calls listener(session) whenever the operator signs in or out. Returns an unsubscribe function. */
export function onOperatorSessionChange(listener) {
  sessionListeners.add(listener);
  return () => sessionListeners.delete(listener);
}

async function loadColorado() {
  const response = await fetch(COLORADO_DATA_URL);
  if (!response.ok) throw new Error(`Colorado data: HTTP ${response.status}`);
  return response.json();
}

export function createClientFromUrl(href = globalThis.location?.href ?? "http://localhost/") {
  const params = new URL(href).searchParams;
  const getToken = () => operatorToken;
  // A 401 on an admin route means the token expired or was signed out elsewhere.
  const onUnauthorized = () => setOperatorSession(null);

  const servedLive = globalThis.document?.querySelector('meta[name="data-source"]')?.content === "live";
  if (params.get("api") === "live" || (servedLive && !params.has("api") && !params.has("scenario"))) {
    return { mode: "live", client: createApiClient({ baseUrl: params.get("apiBase") ?? "", getToken, onUnauthorized }) };
  }

  const scenario = params.get("scenario") ?? "colorado";
  const latencyMs = Number(params.get("latency") ?? 0);
  return {
    mode: "mock",
    scenario,
    client: createApiClient({ fetch: createMockFetch({ scenario, latencyMs, loadColorado }), getToken, onUnauthorized }),
  };
}
