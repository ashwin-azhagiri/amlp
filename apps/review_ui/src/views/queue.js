// Review queue: open sites that need a person to look at them.
// Sorting comes from the API (High, Medium, Low, no prediction, then ID).

import { h } from "../ui/dom.js";
import { categoryBadge, CHANGE_STATUS_LABELS, formatWells, reasonTags, siteLink } from "../ui/format.js";
import { loadInto, empty } from "../ui/states.js";

const FILTERS = [
  { id: "needs_review", label: "Needs review", review: "needs_review", blurb: "Sites with no official priority, new to the inventory, or with changed source data." },
  { id: "changed", label: "Changed", review: "changed", blurb: "Sites that are new or changed since the previous snapshot." },
  { id: "all", label: "All sites", review: undefined, blurb: "Every open site in the active snapshot, by Location ID." },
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
    return [
      h("p", { class: "summary" }, `${items.length} site${items.length === 1 ? "" : "s"} · snapshot `, h("code", {}, snapshot_id)),
      queueTable(items),
    ];
  }, { message: "Loading the queue…" });
}

function queueTable(items) {
  return h(
    "div",
    { class: "table-wrap" },
    h(
      "table",
      { class: "data-table" },
      h(
        "thead",
        {},
        h("tr", {}, ["Location ID", "Model suggestion", "Official", "Review reason", "Remaining wells", "Status"].map((label) => h("th", { scope: "col" }, label))),
      ),
      h(
        "tbody",
        {},
        items.map((site) =>
          h(
            "tr",
            {},
            h("td", {}, siteLink(site.location_id)),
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
