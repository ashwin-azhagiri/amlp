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

/** "Medium · score 45" style suffix; null when ECMC published no score. */
export function formatScore(score) {
  return score === null || score === undefined ? null : `score ${score}`;
}

// Inspection record kinds in the ECMC inspection extract (record_kind).
export const FINDING_KIND_LABELS = {
  locations: "Location",
  correctiveactions: "Corrective action",
  stormwaters: "Stormwater",
  reclamations: "Reclamation",
  tankberms: "Tank berm",
  productioncomments: "Production comment",
  wellidles: "Idle well",
  bradenheads: "Bradenhead",
  uics: "Underground injection",
  pits: "Pit",
  spills: "Spill",
  environmental: "Environmental",
  workovercomments: "Workover comment",
  cements: "Cement",
  complaints: "Complaint",
  welldrills: "Well drilling",
  wastemanagement: "Waste management",
  stimulations: "Stimulation",
};

export function findingKindLabel(kind) {
  return FINDING_KIND_LABELS[kind] ?? kind;
}

// UNCONFIRMED reading of inspection result codes. ECMC has not published a
// code list for the extract; these are inferred from how the codes are used,
// so the page always shows the raw code next to the reading and keeps colors
// neutral (no pass/fail styling). Correct this table once ECMC confirms.
export const RESULT_CODE_LABELS = {
  S: "satisfactory (unconfirmed)",
  U: "unsatisfactory (unconfirmed)",
  V: "violation (unconfirmed)",
  Y: "leak found (unconfirmed)",
  N: "no leak found (unconfirmed)",
  SC: "unconfirmed meaning",
  ADEQUATE: "adequate",
  INADEQUATE: "inadequate",
};

export function formatResultCode(code) {
  if (!code) return null;
  const reading = RESULT_CODE_LABELS[code.toUpperCase()];
  return h("span", { class: "result-code", title: reading ? `Result code ${code}: ${reading}` : `Result code ${code}` }, h("code", {}, code), reading ? ` ${reading}` : null);
}

/** Unix seconds → local "HH:MM" (today) or date and time. */
export function formatExpiry(seconds) {
  const date = new Date(seconds * 1000);
  const sameDay = date.toDateString() === new Date().toDateString();
  const time = date.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  return sameDay ? time : `${date.toLocaleDateString(undefined, { month: "short", day: "numeric" })} ${time}`;
}
