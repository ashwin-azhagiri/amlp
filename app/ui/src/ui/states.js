// Loading, empty and error states, shared by every page.

import { h, mount } from "./dom.js";

export function loading(message = "Loading…") {
  return h("div", { class: "state loading", role: "status", "aria-live": "polite" }, h("span", { class: "spinner" }), message);
}

export function empty(message) {
  return h("div", { class: "state empty" }, message);
}

const ERROR_TITLES = {
  site_not_found: "Site not found",
  invalid_request: "Check your input",
  service_unavailable: "Service unavailable",
  network_error: "Can't reach the service",
  snapshot_changed: "Data was updated",
  authentication_required: "Sign-in needed",
  operator_required: "Operator account needed",
  too_many_attempts: "Too many attempts",
  import_in_progress: "An import is already running",
  upload_too_large: "Upload too large",
  job_not_found: "Job not found",
};

/** Show the API's message to people; branch only on error.code. */
export function errorState(error, { onRetry } = {}) {
  if (error?.name === "AbortError") return null;
  const code = error?.code ?? "internal_error";
  const retryable = ["service_unavailable", "network_error", "internal_error", "snapshot_changed"].includes(code);
  return h(
    "div",
    { class: `state error code-${code}`, role: "alert" },
    h("strong", {}, ERROR_TITLES[code] ?? "Something went wrong"),
    h("p", {}, error?.message ?? "The request could not be completed."),
    retryable && onRetry ? h("button", { type: "button", onClick: onRetry }, "Try again") : null,
  );
}

/**
 * Run an async load into a container with loading and error states.
 * @param {HTMLElement} container
 * @param {() => Promise<Node|Node[]>} load Returns what to show on success.
 */
export async function loadInto(container, load, { message } = {}) {
  mount(container, loading(message));
  try {
    const content = await load();
    mount(container, content);
  } catch (error) {
    if (error?.name === "AbortError") return;
    mount(container, errorState(error, { onRetry: () => loadInto(container, load, { message }) }));
  }
}
