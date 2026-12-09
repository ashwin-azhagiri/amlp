// Site search (#/sites) and site detail (#/sites/{location_id}).

import { isValidLocationId } from "../api/index.js";
import { h } from "../ui/dom.js";
import {
  categoryBadge,
  CHANGE_FIELD_LABELS,
  CHANGE_STATUS_LABELS,
  formatCount,
  formatDate,
  formatWells,
  reasonTags,
  siteLink,
} from "../ui/format.js";
import { empty, loadInto } from "../ui/states.js";
import { browseContext } from "../ui/browse.js";

export const title = "Site lookup";

export function render({ client, params, query, container }) {
  const locationId = params[0];
  const results = h("div", { class: "results" });
  container.append(searchForm(query.get("q") ?? locationId ?? ""), results);

  if (locationId) {
    const nav = browseNav(locationId);
    if (nav) container.insertBefore(nav, results);
    loadInto(results, async () => detail(await client.getPrediction(locationId)), { message: `Loading site ${locationId}…` });
    return;
  }

  const q = query.get("q");
  if (!q) {
    results.append(empty("Enter an ECMC Location ID, or the first digits of one, to look up a site."));
    return;
  }
  loadInto(results, async () => {
    const page = await client.listSites({ q, limit: 100 });
    if (page.items.length === 1 && page.items[0].location_id === q) {
      location.hash = `#/sites/${encodeURIComponent(q)}`;
      return [];
    }
    if (page.items.length === 0) return empty(`No open site has a Location ID starting with ${q}.`);
    return [
      h("p", { class: "summary" }, `${page.items.length}${page.next_offset ? "+" : ""} matching site${page.items.length === 1 && !page.next_offset ? "" : "s"}`),
      h(
        "ul",
        { class: "match-list" },
        page.items.map((site) =>
          h("li", {}, siteLink(site.location_id), " ", categoryBadge(site.predicted_category, "model"), " ", categoryBadge(site.official_category, "official")),
        ),
      ),
      page.next_offset ? h("p", { class: "muted" }, "Showing the first 100. Type more digits to narrow the search.") : null,
    ];
  });
}

function searchForm(initial) {
  const input = h("input", {
    type: "search",
    name: "q",
    value: initial,
    inputmode: "numeric",
    autocomplete: "off",
    placeholder: "e.g. 159818",
    "aria-label": "ECMC Location ID",
    "aria-describedby": "search-hint",
  });
  const hint = h("p", { id: "search-hint", class: "hint" }, "1 to 12 digits. Partial IDs list matching sites.");
  return h(
    "form",
    {
      class: "search",
      role: "search",
      onSubmit(event) {
        event.preventDefault();
        const value = input.value.trim();
        if (!isValidLocationId(value)) {
          hint.textContent = "Location IDs are 1 to 12 digits, with no letters or spaces.";
          hint.classList.add("invalid");
          input.focus();
          return;
        }
        location.hash = `#/sites?q=${encodeURIComponent(value)}`;
      },
    },
    h("header", { class: "page-header" }, h("h1", {}, "Site lookup")),
    h("div", { class: "search-row" }, input, h("button", { type: "submit" }, "Look up")),
    hint,
  );
}

function detail(prediction) {
  const { site, evidence } = prediction;
  const disagree =
    prediction.official_category && prediction.predicted_category && prediction.official_category !== prediction.predicted_category;

  return h(
    "article",
    { class: "site-detail" },
    h("h2", {}, `Site ${site.location_id}`),
    site.review_reasons.length ? h("p", { class: "review-banner" }, "Needs review: ", reasonTags(site.review_reasons)) : null,

    h(
      "section",
      { class: "category-compare", "aria-label": "Official and model categories" },
      h(
        "div",
        { class: "card official-card" },
        h("h3", {}, "Official priority"),
        categoryBadge(prediction.official_category, "official"),
        h("p", { class: "muted" }, prediction.official_category ? "Published by ECMC." : "ECMC has not published a priority for this site."),
      ),
      h(
        "div",
        { class: "card model-card" },
        h("h3", {}, "Model suggestion"),
        categoryBadge(prediction.predicted_category, "model"),
        h("p", { class: "muted" }, "Provisional. Supports review; does not replace the official priority."),
      ),
    ),
    disagree ? h("p", { class: "note" }, "The model suggestion differs from the official priority.") : null,

    h("h3", {}, "Site record"),
    h(
      "dl",
      { class: "facts" },
      fact("Remaining wells", formatWells(site.remaining_wells)),
      fact(
        "Map location",
        site.coordinates
          ? [
              `${site.coordinates.latitude.toFixed(5)}, ${site.coordinates.longitude.toFixed(5)} `,
              h("a", { href: `#/map?site=${encodeURIComponent(site.location_id)}`, class: "inline-action" }, "Show on map"),
            ]
          : h("span", { class: "unknown" }, "No single map point (not shown on the map)"),
      ),
      fact("Change since last snapshot", CHANGE_STATUS_LABELS[site.change_status] ?? site.change_status),
    ),

    h("h3", {}, "Evidence"),
    h(
      "dl",
      { class: "facts" },
      fact("Last inspection", formatDate(evidence.last_inspection_date)),
      fact("Inspections in last 3 years", formatCount(evidence.inspection_count_3y)),
      fact("Source record", sourceLink(evidence.source_url)),
    ),

    prediction.changes.length ? changesTable(prediction) : null,

    h(
      "footer",
      { class: "provenance" },
      h("span", {}, "Snapshot ", h("code", {}, prediction.snapshot_id)),
      prediction.previous_snapshot_id ? h("span", {}, " · previous ", h("code", {}, prediction.previous_snapshot_id)) : null,
      h("span", {}, " · model ", h("code", {}, prediction.model_version)),
    ),
  );
}

function fact(label, value) {
  return [h("dt", {}, label), h("dd", {}, value)];
}

function sourceLink(url) {
  if (!url) return h("span", { class: "unknown" }, "Not available");
  // Only link to web addresses; anything else is shown as text.
  if (!/^https?:\/\//i.test(url)) return url;
  return h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, "Open ECMC record");
}

function changesTable(prediction) {
  const show = (value) => (value === null || value === undefined ? h("span", { class: "unknown" }, "Unknown") : String(value));
  return [
    h("h3", {}, "What changed"),
    h(
      "table",
      { class: "data-table" },
      h("thead", {}, h("tr", {}, ["Field", "Before", "After"].map((label) => h("th", { scope: "col" }, label)))),
      h(
        "tbody",
        {},
        prediction.changes.map((change) =>
          h("tr", {}, h("td", {}, CHANGE_FIELD_LABELS[change.field] ?? change.field), h("td", {}, show(change.before)), h("td", {}, show(change.after))),
        ),
      ),
    ),
  ];
}

// Previous / Next through the list the reviewer opened this site from.
// Arrow keys do the same when focus is not in a text field.
function browseNav(locationId) {
  const context = browseContext(locationId);
  if (!context) return null;
  const go = (id) => {
    if (id) location.hash = `#/sites/${encodeURIComponent(id)}`;
  };
  const onKey = (event) => {
    if (!nav.isConnected) {
      removeEventListener("keydown", onKey);
      return;
    }
    if (event.target.closest?.("input, select, textarea") || event.metaKey || event.ctrlKey || event.altKey) return;
    if (event.key === "ArrowLeft") go(context.previous);
    if (event.key === "ArrowRight") go(context.next);
  };
  addEventListener("keydown", onKey);
  const nav = h(
    "nav",
    { class: "browse-nav", "aria-label": "Browse sites" },
    h("a", { href: context.href, class: "back-link" }, `← Back to ${context.label}`),
    h("span", { class: "muted" }, `Site ${context.position} of ${context.total}`),
    h("span", { class: "browse-buttons" },
      h("button", { type: "button", class: "secondary", disabled: !context.previous, title: "Previous site (←)", onClick: () => go(context.previous) }, "‹ Previous"),
      h("button", { type: "button", class: "secondary", disabled: !context.next, title: "Next site (→)", onClick: () => go(context.next) }, "Next ›"),
    ),
  );
  return nav;
}
