// Review queue: open sites that need a person to look at them.
// Default order comes from the API (High, Medium, Low, no prediction, then ID).
// Filters, sorting and paging run in the browser on the loaded list and are
// kept in the URL, so a filtered view can be shared or reached from a chart.

import { h, mount } from "../ui/dom.js";
import { categoryBadge, CHANGE_STATUS_LABELS, formatWells, reasonTags, siteLink } from "../ui/format.js";
import { activeFilterCount, applyFilters, readFilters } from "../ui/filters.js";
import { loadInto, empty } from "../ui/states.js";
import { replaceQuery } from "../router.js";
import { setBrowseList } from "../ui/browse.js";
import { hasNames } from "../ui/search.js";

const FILTERS = [
  { id: "needs_review", label: "Needs review", review: "needs_review", blurb: "Sites with no official priority, new to the inventory, or with changed source data." },
  { id: "changed", label: "Changed", review: "changed", blurb: "Sites that are new or changed since the previous snapshot." },
  { id: "all", label: "All sites", review: undefined, blurb: "Every open site in the active snapshot, by Location ID." },
];

const PAGE_SIZE = 50;
const CATEGORY_RANK = { High: 0, Medium: 1, Low: 2 };

const COLUMNS = [
  { key: "location_id", label: "Location ID", value: (s) => s.location_id },
  { key: "name", label: "Site name", value: (s) => (s.site_name ?? "\uffff").toLowerCase(), needsNames: true },
  { key: "model", label: "Model suggestion", value: (s) => CATEGORY_RANK[s.predicted_category] ?? 3 },
  { key: "official", label: "Official", value: (s) => CATEGORY_RANK[s.official_category] ?? 3 },
  { key: "reason", label: "Review reason", value: (s) => s.review_reasons.join(",") },
  { key: "wells", label: "Remaining wells", value: (s) => s.remaining_wells ?? -1, numeric: true },
  { key: "status", label: "Status", value: (s) => s.change_status },
];


export const title = "Review queue";

export function render({ client, query, container }) {
  const filter = FILTERS.find((f) => f.id === query.get("filter")) ?? FILTERS[0];
  const results = h("div", { class: "results" });

  container.append(
    h("header", { class: "page-header" }, h("h1", {}, title), h("p", { class: "muted" }, filter.blurb)),
    h(
      "nav",
      { class: "tabs", "aria-label": "Queue filter" },
      FILTERS.map((f) =>
        h("a", { href: `#/queue?filter=${f.id}`, class: f.id === filter.id ? "tab active" : "tab", "aria-current": f.id === filter.id ? "page" : null }, f.label),
      ),
    ),
    results,
  );

  loadInto(results, async () => {
    const { snapshot_id, items } = await client.listAllSites({ review: filter.review });
    if (items.length === 0) {
      return empty(filter.id === "all" ? "No open sites in this snapshot." : "Nothing to review right now.");
    }
    return interactiveList({ items, snapshot_id, filter, query });
  }, { message: "Loading the queue…" });
}

function interactiveList({ items, snapshot_id, filter, query }) {
  const summary = h("p", { class: "summary", "aria-live": "polite" });
  const tableArea = h("div");
  let shown = PAGE_SIZE;

  function update(changes, { resetPaging = true } = {}) {
    for (const [key, value] of Object.entries(changes)) {
      if (value) query.set(key, value);
      else query.delete(key);
    }
    replaceQuery(query);
    if (resetPaging) shown = PAGE_SIZE;
    draw();
  }

  function sortedRows(rows) {
    const column = COLUMNS.find((c) => c.key === query.get("sort"));
    if (!column) return rows; // API order
    const direction = query.get("dir") === "desc" ? -1 : 1;
    return [...rows].sort((a, b) => {
      const x = column.value(a);
      const y = column.value(b);
      return (x < y ? -1 : x > y ? 1 : 0) * direction || (a.location_id < b.location_id ? -1 : 1);
    });
  }

  function draw() {
    const filters = readFilters(query);
    const rows = sortedRows(applyFilters(items, filters));
    setBrowseList(rows.map((site) => site.location_id), `${filter.label}${activeFilterCount(filters) ? " (filtered)" : ""}`, `#${location.hash.slice(1)}`);

    mount(
      summary,
      `${rows.length} of ${items.length} site${items.length === 1 ? "" : "s"} · snapshot `,
      h("code", {}, snapshot_id),
    );
    if (rows.length === 0) {
      mount(tableArea, empty("No sites match these filters."), clearButton(filters));
      return;
    }
    const page = rows.slice(0, shown);
    mount(
      tableArea,
      queueTable(page, query, (key) => {
        const same = query.get("sort") === key;
        update({ sort: key, dir: same && query.get("dir") !== "desc" ? "desc" : "asc" }, { resetPaging: false });
      }),
      rows.length > shown
        ? h(
            "div",
            { class: "more-row" },
            h("span", { class: "muted" }, `Showing ${page.length} of ${rows.length}`),
            h("button", { type: "button", class: "secondary", onClick: () => { shown += PAGE_SIZE; draw(); } }, `Show ${Math.min(PAGE_SIZE, rows.length - shown)} more`),
            h("button", { type: "button", class: "secondary", onClick: () => { shown = rows.length; draw(); } }, "Show all"),
          )
        : null,
    );
  }

  function clearButton(filters) {
    return activeFilterCount(filters)
      ? h("button", { type: "button", class: "secondary", onClick: () => update({ model: null, official: null, wells: null, reason: null, pin: null, id: null }) }, "Clear filters")
      : null;
  }

  draw();
  return [summary, tableArea];
}

function queueTable(items, query, onSort) {
  // The site name column appears only when the data includes names.
  const withNames = hasNames(items);
  const columns = COLUMNS.filter((column) => withNames || !column.needsNames);
  const sortKey = query.get("sort");
  const direction = query.get("dir") === "desc" ? "descending" : "ascending";
  return h(
    "div",
    { class: "table-wrap" },
    h(
      "table",
      { class: "data-table clickable-rows" },
      h(
        "thead",
        {},
        h(
          "tr",
          {},
          columns.map((column) =>
            h(
              "th",
              { scope: "col", class: column.numeric ? "num" : null, "aria-sort": sortKey === column.key ? direction : "none" },
              h(
                "button",
                { type: "button", class: "sort-button", title: `Sort by ${column.label}`, onClick: () => onSort(column.key) },
                column.label,
                h("span", { class: "sort-mark", "aria-hidden": "true" }, sortKey === column.key ? (direction === "descending" ? " ▼" : " ▲") : " ↕"),
              ),
            ),
          ),
        ),
      ),
      h(
        "tbody",
        {},
        items.map((site) =>
          h(
            "tr",
            {
              // The whole row opens the site; the ID link stays for keyboard and new-tab use.
              onClick: (event) => {
                if (event.target.closest("a")) return;
                location.hash = `#/sites/${encodeURIComponent(site.location_id)}`;
              },
            },
            h("td", {}, siteLink(site.location_id)),
            withNames ? h("td", { class: "site-name-cell" }, site.site_name ?? h("span", { class: "unknown" }, "Not recorded")) : null,
            h("td", {}, categoryBadge(site.predicted_category, "model")),
            h("td", {}, categoryBadge(site.official_category, "official")),
            h("td", {}, reasonTags(site.review_reasons)),
            h("td", { class: "num" }, formatWells(site.remaining_wells)),
            h("td", {}, CHANGE_STATUS_LABELS[site.change_status] ?? site.change_status),
          ),
        ),
      ),
    ),
  );
}
