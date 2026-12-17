// Site filters shared by the queue, site lookup and charts. Filters live in the URL
// (#/queue?filter=all&model=High&official=Low), so any view can link to a
// filtered list and the result can be bookmarked or shared.

import { CATEGORIES } from "./format.js";

// "none" stands for a null category (no prediction / not published).
export const CATEGORY_VALUES = [...CATEGORIES, "none"];

export const WELL_BUCKETS = ["0", "1", "2–5", "6+", "Unknown"];

function categoryMatches(value, wanted) {
  return wanted === "none" ? value === null : value === wanted;
}

export function wellBucket(count) {
  if (count === null || count === undefined) return "Unknown";
  if (count === 0) return "0";
  if (count === 1) return "1";
  if (count <= 5) return "2–5";
  return "6+";
}

/** Read the site filters from a URLSearchParams. Unknown values are ignored. */
export function readFilters(query) {
  const pick = (name, allowed) => (allowed.includes(query.get(name)) ? query.get(name) : null);
  const pin = query.get("pin");
  return {
    model: pick("model", CATEGORY_VALUES),
    official: pick("official", CATEGORY_VALUES),
    wells: pick("wells", WELL_BUCKETS),
    reason: query.get("reason") || null,
    pin: pin === "yes" || pin === "no" ? pin : null,
    id: /^[0-9]{1,12}$/.test(query.get("id") ?? "") ? query.get("id") : null,
  };
}

export function applyFilters(items, filters) {
  return items.filter(
    (site) =>
      (!filters.model || categoryMatches(site.predicted_category, filters.model)) &&
      (!filters.official || categoryMatches(site.official_category, filters.official)) &&
      (!filters.wells || wellBucket(site.remaining_wells) === filters.wells) &&
      (!filters.reason || site.review_reasons.includes(filters.reason)) &&
      (!filters.pin || (filters.pin === "yes") === (site.coordinates !== null)) &&
      (!filters.id || site.location_id.startsWith(filters.id)),
  );
}

export function activeFilterCount(filters) {
  return Object.values(filters).filter(Boolean).length;
}

/** Link to the full site list with the given filters, e.g. from a chart bar. */
export function sitesLink(filters) {
  const query = new URLSearchParams({ filter: "all" });
  for (const [key, value] of Object.entries(filters)) if (value) query.set(key, value);
  return `#/queue?${query}`;
}
