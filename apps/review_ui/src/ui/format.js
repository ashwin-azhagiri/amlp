// Shared display rules from API.md. Every page formats data through these, so
// null, zero and category handling stay consistent.

import { h } from "./dom.js";

export const CATEGORIES = ["High", "Medium", "Low"];

export const REVIEW_REASON_LABELS = {
  no_official_priority: "No official priority",
  new_site: "New site",
  data_changed: "Data changed",
};

export const CHANGE_STATUS_LABELS = {
  new: "New",
  changed: "Changed",
  unchanged: "Unchanged",
  no_comparison: "No earlier snapshot",
};

export const CHANGE_FIELD_LABELS = {
  remaining_wells: "Remaining wells",
  well_membership: "Wells at site",
  well_attributes: "Well attributes",
  inspection_records: "Latest inspection",
  official_category: "Official category",
};

/**
 * Category badge. Official and model categories look different on purpose:
 * official is a solid badge, the model suggestion is outlined and labeled.
 * @param {"Low"|"Medium"|"High"|null} category
 * @param {"official"|"model"} kind
 */
export function categoryBadge(category, kind) {
  const label = kind === "model" ? "Model" : "Official";
  if (category === null || category === undefined) {
    const text = kind === "model" ? "No prediction" : "Not published";
    return h("span", { class: `badge ${kind} none`, title: `${label}: ${text}` }, text);
  }
  return h(
    "span",
    { class: `badge ${kind} cat-${category.toLowerCase()}`, title: `${label} category: ${category}` },
    kind === "model" ? h("span", { class: "badge-kind" }, "Model ") : null,
    category,
  );
}

/** Zero and unknown are different: 0 wells is a fact, null is missing data. */
export function formatWells(count) {
  if (count === null || count === undefined) return h("span", { class: "unknown" }, "Unknown");
  return `${count}`;
}

export function formatDate(value) {
  if (!value) return h("span", { class: "unknown" }, "Not recorded");
  const date = new Date(`${value}T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export function formatCount(value) {
  return value === null || value === undefined ? h("span", { class: "unknown" }, "Unknown") : `${value}`;
}

export function reasonTags(reasons) {
  if (!reasons?.length) return h("span", { class: "muted" }, "None");
  return reasons.map((reason) => h("span", { class: `tag reason-${reason}` }, REVIEW_REASON_LABELS[reason] ?? reason));
}

export function siteLink(locationId) {
  return h("a", { href: `#/sites/${encodeURIComponent(locationId)}`, class: "site-link" }, locationId);
}

// ECMC facility status codes seen on open-site wells. Unknown codes show as-is.
export const WELL_STATUS_LABELS = {
  PA: "Plugged and abandoned",
  SI: "Shut in",
  PR: "Producing",
  TA: "Temporarily abandoned",
  AL: "Abandoned location",
  IJ: "Injecting",
  AC: "Active",
  DG: "Drilling",
  WO: "Waiting on completion",
};

export function formatWellStatus(code, date) {
  if (!code) return h("span", { class: "unknown" }, "Not recorded");
  const label = WELL_STATUS_LABELS[code] ? `${WELL_STATUS_LABELS[code]} (${code})` : code;
  return date ? `${label} · ${formatDate(date)}` : label;
}

export function formatLatLong(latitude, longitude) {
  return `${latitude.toFixed(6)}, ${longitude.toFixed(6)}`;
}
