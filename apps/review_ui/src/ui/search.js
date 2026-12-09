// One search box for Location ID, site name or well API, run in the browser
// over the site export. site_name and well_apis are optional fields (not in
// the v1 OpenAPI yet); without them only Location IDs can match.

const RANK = { exact_id: 0, id: 1, api: 2, name_start: 3, name: 4 };

export function hasNames(items) {
  return items.some((site) => site.site_name || site.well_apis?.length);
}

const digitsOf = (text) => text.replace(/\D/g, "");

/**
 * @returns {Array<{site: object, matched: "exact_id"|"id"|"api"|"name_start"|"name", api?: string}>}
 */
export function searchSites(items, text) {
  const query = text.trim();
  if (!query) return [];
  const lower = query.toLowerCase();
  const isNumber = /^\d+$/.test(query);
  // Well APIs are typed with or without dashes and the 05 state prefix.
  const apiDigits = /^[\d\s-]+$/.test(query) ? digitsOf(query) : "";

  const results = [];
  for (const site of items) {
    let hit = null;
    if (isNumber && site.location_id === query) hit = { matched: "exact_id" };
    else if (isNumber && site.location_id.startsWith(query)) hit = { matched: "id" };
    if (!hit && apiDigits.length >= 5) {
      const api = (site.well_apis ?? []).find((value) => digitsOf(value).includes(apiDigits));
      if (api) hit = { matched: "api", api };
    }
    if (!hit && lower.length >= 2 && site.site_name) {
      const name = site.site_name.toLowerCase();
      if (name.startsWith(lower)) hit = { matched: "name_start" };
      else if (name.includes(lower)) hit = { matched: "name" };
    }
    if (hit) results.push({ site, ...hit });
  }
  return results.sort(
    (a, b) => RANK[a.matched] - RANK[b.matched] || (a.site.location_id < b.site.location_id ? -1 : 1),
  );
}
