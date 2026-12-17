// Site search (#/sites) and site detail (#/sites/{location_id}).

import { h } from "../ui/dom.js";
import {
  categoryBadge,
  CHANGE_FIELD_LABELS,
  CHANGE_STATUS_LABELS,
  findingKindLabel,
  formatCount,
  formatDate,
  formatResultCode,
  formatScore,
  formatWells,
  formatWellStatus,
  reasonTags,
  REVIEW_REASON_LABELS,
  siteLink,
} from "../ui/format.js";
import { applyFilters, CATEGORY_VALUES, readFilters, WELL_BUCKETS } from "../ui/filters.js";
import { empty, errorState, loadInto } from "../ui/states.js";
import { browseContext, setBrowseList } from "../ui/browse.js";
import { hasNames, searchSites } from "../ui/search.js";

export const title = "Site lookup";

const FILTER_KEYS = ["model", "official", "wells", "reason", "pin"];
const PAGE_SIZE = 100;

export function render({ client, getExport, params, query, container }) {
  const locationId = params[0];
  const results = h("div", { class: "results" });

  if (locationId) {
    container.append(searchForm(query.get("q") ?? locationId, null), results);
    const nav = browseNav(locationId);
    if (nav) container.insertBefore(nav, results);
    loadInto(results, async () => detail(await client.getPrediction(locationId), client), { message: `Loading site ${locationId}…` });
    return;
  }

  const q = query.get("q") ?? "";
  const filters = readFilters(query);
  const filtering = FILTER_KEYS.some((key) => filters[key]);
  container.append(searchForm(q, filters), results);

  if (!q && !filtering) {
    results.append(empty("Search by Location ID, site name or well API, or choose filters to list matching sites."));
    return;
  }
  loadInto(results, async () => {
    const { items } = await getExport();
    const found = q ? searchSites(items, q) : items.map((site) => ({ site }));
    const kept = new Set(applyFilters(found.map((m) => m.site), filters));
    const matches = found.filter((m) => kept.has(m.site));

    // A single text match (or an exact ID) opens the site, unless filters are set.
    if (q && !filtering && (matches.length === 1 || matches[0]?.matched === "exact_id")) {
      location.hash = `#/sites/${encodeURIComponent(matches[0].site.location_id)}`;
      return [];
    }
    setBrowseList(matches.map((m) => m.site.location_id), "Site lookup results", location.hash);
    const namesNote = hasNames(items)
      ? null
      : h("p", { class: "note" }, "This data source does not include site names or well APIs yet, so only Location IDs can be searched.");
    if (matches.length === 0) {
      return [empty(q ? `No open site matches “${q}”${filtering ? " with these filters" : ""}.` : "No sites match these filters."), namesNote];
    }

    const list = h("ul", { class: "match-list" });
    const summary = h("p", { class: "summary", "aria-live": "polite" });
    const more = h("div", { class: "more-row" });
    let shown = 0;
    const showMore = (count) => {
      const next = matches.slice(shown, shown + count);
      list.append(...next.map(matchItem));
      shown += next.length;
      summary.textContent = `${matches.length} matching site${matches.length === 1 ? "" : "s"}${shown < matches.length ? ` · showing ${shown}` : ""}`;
      more.replaceChildren(
        ...(shown < matches.length
          ? [
              h("button", { type: "button", class: "secondary", onClick: () => showMore(PAGE_SIZE) }, `Show ${Math.min(PAGE_SIZE, matches.length - shown)} more`),
              h("button", { type: "button", class: "secondary", onClick: () => showMore(matches.length) }, "Show all"),
            ]
          : []),
      );
    };
    showMore(PAGE_SIZE);
    return [namesNote, summary, list, more];
  });
}

function matchItem({ site, matched, api }) {
  return h(
    "li",
    {},
    siteLink(site.location_id),
    site.site_name ? h("span", { class: "site-name" }, ` ${site.site_name}`) : null,
    matched === "api" ? h("span", { class: "tag" }, `Well API ${api}`) : null,
    " ",
    categoryBadge(site.predicted_category, "model"),
    " ",
    categoryBadge(site.official_category, "official"),
    h("span", { class: "muted" }, " · wells "),
    formatWells(site.remaining_wells),
  );
}

// Search box, plus filters on the lookup page (filters is null on site detail).
function searchForm(initial, filters) {
  const input = h("input", {
    type: "search",
    name: "q",
    value: initial,
    autocomplete: "off",
    maxlength: 80,
    placeholder: "e.g. 159818, WRS A 1 or 05-103-40674",
    "aria-describedby": "search-hint",
  });
  const hint = h("p", { id: "search-hint", class: "hint" }, "Location ID (or its first digits), part of a site name, or a well API with or without dashes.");

  const go = (form) => {
    const params = new URLSearchParams();
    const text = input.value.trim();
    if (text) params.set("q", text);
    if (filters) for (const key of FILTER_KEYS) if (form.elements[key]?.value) params.set(key, form.elements[key].value);
    if (!filters && !text) {
      hint.textContent = "Type a Location ID, site name or well API.";
      hint.classList.add("invalid");
      input.focus();
      return;
    }
    const target = `#/sites${params.size ? `?${params}` : ""}`;
    if (location.hash === target) dispatchEvent(new HashChangeEvent("hashchange"));
    else location.hash = target;
  };

  const select = (label, name, options) =>
    h(
      "label",
      { class: "field" },
      h("span", {}, label),
      h(
        "select",
        { name, onChange: (event) => go(event.target.form) },
        h("option", { value: "" }, "Any"),
        options.map(([value, text]) => h("option", { value, selected: filters?.[name] === value }, text)),
      ),
    );

  return h(
    "form",
    {
      class: filters ? "search toolbar lookup-toolbar" : "search",
      role: "search",
      onSubmit(event) {
        event.preventDefault();
        go(event.target);
      },
    },
    h("header", { class: "page-header" }, h("h1", {}, "Site lookup")),
    h(
      "div",
      { class: "toolbar-fields" },
      h("label", { class: "field search-field" }, h("span", {}, "Location ID, site name or well API"),
        h("span", { class: "search-row" }, input, h("button", { type: "submit" }, "Look up"))),
      filters
        ? [
            select("Model suggestion", "model", CATEGORY_VALUES.map((v) => [v, v === "none" ? "None" : v])),
            select("Official", "official", CATEGORY_VALUES.map((v) => [v, v === "none" ? "Not published" : v])),
            select("Remaining wells", "wells", WELL_BUCKETS.map((v) => [v, v])),
            select("Review reason", "reason", Object.entries(REVIEW_REASON_LABELS)),
            select("Map point", "pin", [["yes", "On the map"], ["no", "Not on the map"]]),
            h("button", { type: "button", class: "secondary reset", onClick: () => { location.hash = "#/sites"; } }, "Reset"),
          ]
        : null,
    ),
    hint,
  );
}

function detail(prediction, client) {
  const { site, evidence } = prediction;
  const disagree =
    prediction.official_category && prediction.predicted_category && prediction.official_category !== prediction.predicted_category;

  return h(
    "article",
    { class: "site-detail" },
    h("h2", {}, `Site ${site.location_id}`, site.site_name ? h("span", { class: "site-name" }, ` · ${site.site_name}`) : null),
    site.review_reasons.length ? h("p", { class: "review-banner" }, "Needs review: ", reasonTags(site.review_reasons)) : null,

    h(
      "section",
      { class: "category-compare", "aria-label": "Official and model categories" },
      h(
        "div",
        { class: "card official-card" },
        h("h3", {}, "Official priority"),
        h(
          "p",
          { class: "category-line" },
          categoryBadge(prediction.official_category, "official"),
          formatScore(site.official_score) ? h("span", { class: "score" }, ` · ${formatScore(site.official_score)}`) : null,
        ),
        h(
          "p",
          { class: "muted" },
          prediction.official_category
            ? `Published by ECMC${formatScore(site.official_score) ? "; a higher score means a higher priority" : ""}.`
            : "ECMC has not published a priority for this site.",
        ),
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
      site.site_name !== undefined ? fact("Site name", site.site_name ?? h("span", { class: "unknown" }, "Not recorded")) : null,
      Array.isArray(site.well_apis) ? fact("Well APIs", wellApiList(site.well_apis)) : null,
      site.county !== undefined ? fact("County", site.county ? `${site.county}, ${site.state ?? "Colorado"}` : h("span", { class: "unknown" }, "Not recorded")) : null,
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
      attributeFacts(prediction.attributes ?? site.attributes),
    ),

    h("h3", {}, "Evidence"),
    h(
      "dl",
      { class: "facts" },
      fact("Last inspection", formatDate(evidence.last_inspection_date)),
      fact("Inspections in last 3 years", formatCount(evidence.inspection_count_3y)),
      fact("Source record", sourceLink(evidence.source_url)),
    ),

    prediction.inspection_summary !== undefined ? inspectionSection(prediction, client) : null,

    Array.isArray(prediction.wells) && prediction.wells.length ? wellsTable(prediction.wells) : null,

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
    prediction.previous_snapshot_id
      ? h("p", { class: "muted" }, "Compared with ", h("code", {}, prediction.previous_snapshot_id), ".")
      : null,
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

// Extra descriptive fields as a generic list, rendered only when a response
// carries `attributes`: [{ key, label, value, source? }]. Unknown values show as "Unknown";
// anything that is not text or a number is skipped rather than guessed at.
export function attributeFacts(attributes) {
  if (!Array.isArray(attributes)) return [];
  return attributes
    .filter((a) => a && typeof a.key === "string" && (a.value === null || ["string", "number"].includes(typeof a.value)))
    .map((a) => {
      const value =
        a.value === null || a.value === ""
          ? h("span", { class: "unknown" }, "Unknown")
          : typeof a.value === "number"
            ? a.value.toLocaleString()
            : a.value;
      return fact(a.label || a.key, a.source ? [value, h("span", { class: "muted source-note" }, ` · ${a.source}`)] : value);
    });
}

function wellApiList(apis) {
  if (apis.length === 0) return h("span", { class: "unknown" }, "None linked in the November GIS data");
  const chips = (list) => list.map((api) => h("code", { class: "api-chip" }, api));
  if (apis.length <= 6) return h("span", { class: "api-list" }, chips(apis));
  return h(
    "span",
    { class: "api-list" },
    chips(apis.slice(0, 6)),
    h("details", { class: "more-apis" }, h("summary", {}, `${apis.length - 6} more`), chips(apis.slice(6))),
  );
}

// Wells linked to the site in the active GIS snapshot, from the ECMC well records.
function wellsTable(wells) {
  const unknown = (text) => h("span", { class: "unknown" }, text);
  return [
    h("h3", {}, `Wells (${wells.length})`),
    h(
      "div",
      { class: "table-wrap" },
      h(
        "table",
        { class: "data-table" },
        h("thead", {}, h("tr", {}, ["API", "Well name", "Operator", "Status"].map((label) => h("th", { scope: "col" }, label)))),
        h(
          "tbody",
          {},
          wells.map((well) =>
            h(
              "tr",
              {},
              h("td", {}, h("code", {}, well.api)),
              h("td", {}, well.well_name ?? unknown("Not recorded")),
              h("td", {}, well.operator ?? unknown("Not recorded")),
              h("td", {}, formatWellStatus(well.status)),
            ),
          ),
        ),
      ),
    ),
    h("p", { class: "muted" }, "Operator is the operator of record in the ECMC well file, usually the former operator for orphaned wells. Not recorded means the file says UNKNOWN or has none."),
  ];
}

// ECMC inspection history for the site: a summary from the prediction, then
// pages of inspections from GET /sites/{id}/inspections, newest first.
const INSPECTION_PAGE_SIZE = 10;

function inspectionSection(prediction, client) {
  const summary = prediction.inspection_summary;
  const locationId = prediction.site.location_id;
  const heading = h("h3", { id: "inspections" }, "Inspection history");
  const cutoff = h(
    "p",
    { class: "muted" },
    "Inspection history covers the full ECMC extract; the model's inspection inputs use an earlier cutoff, so counts can differ from Last inspection above.",
  );
  if (!summary || summary.inspection_count === 0) {
    return [heading, empty(summary ? "ECMC has no inspections on record for this site." : "Inspection history is not available from this data source."), summary ? cutoff : null];
  }

  const chips = Object.entries(summary.finding_counts ?? {})
    .sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1))
    .map(([kind, count]) => h("span", { class: "tag finding-chip" }, `${findingKindLabel(kind)} ${count}`));
  const facts = h(
    "dl",
    { class: "facts" },
    fact("Inspections", `${summary.inspection_count}`),
    fact("First", formatDate(summary.first_inspection_date)),
    fact("Most recent", formatDate(summary.last_inspection_date)),
    fact("Findings by kind", chips.length ? h("span", { class: "chip-list" }, chips) : h("span", { class: "muted" }, "None recorded")),
  );

  const list = h("ol", { class: "inspection-list" });
  const status = h("p", { class: "summary", "aria-live": "polite" });
  const more = h("div", { class: "more-row" });
  let nextOffset = 0;
  let total = summary.inspection_count;

  async function loadPage() {
    more.replaceChildren(h("span", { class: "muted" }, "Loading inspections…"));
    try {
      const page = await client.getInspections(locationId, { limit: INSPECTION_PAGE_SIZE, offset: nextOffset });
      total = page.total;
      list.append(...page.items.map(inspectionItem));
      nextOffset = page.next_offset;
      status.textContent = `Showing ${list.children.length} of ${total} inspection${total === 1 ? "" : "s"}, newest first`;
      more.replaceChildren(
        nextOffset !== null
          ? h("button", { type: "button", class: "secondary", onClick: loadPage }, `Load ${Math.min(INSPECTION_PAGE_SIZE, total - nextOffset)} more`)
          : "",
      );
    } catch (error) {
      more.replaceChildren(errorState(error, { onRetry: loadPage }));
    }
  }
  loadPage();
  return [heading, facts, cutoff, status, list, more];
}

function inspectionItem(inspection) {
  return h(
    "li",
    { class: "inspection" },
    h(
      "div",
      { class: "inspection-head" },
      h("strong", {}, formatDate(inspection.inspection_date)),
      h("span", { class: "muted" }, " · document ", h("code", {}, inspection.document_number)),
      inspection.well_statuses.length
        ? h(
            "span",
            { class: "well-statuses" },
            inspection.well_statuses.map((w) =>
              h("span", { class: "tag", title: `Well ${w.well_api}: ${w.status ? formatWellStatus(w.status) : "no status"}` }, `${w.well_api} ${w.status ?? "—"}`),
            ),
          )
        : null,
    ),
    inspection.findings.length
      ? h("ul", { class: "findings" }, inspection.findings.map(findingItem))
      : h("p", { class: "muted" }, "No findings recorded."),
  );
}

function findingItem(finding) {
  return h(
    "li",
    { class: "finding" },
    h("span", { class: "finding-kind" }, findingKindLabel(finding.kind)),
    finding.item ? h("span", {}, ` · ${finding.item}`) : null,
    finding.well_api ? h("span", { class: "muted" }, " · well ", h("code", {}, finding.well_api)) : null,
    finding.result_code ? [" · ", formatResultCode(finding.result_code)] : null,
    finding.amount !== null && finding.amount !== undefined ? h("span", {}, ` · amount ${finding.amount}`) : null,
    finding.comment ? h("p", { class: "finding-comment" }, finding.comment) : null,
    finding.corrective_action || finding.due_date
      ? h(
          "p",
          { class: "corrective" },
          h("strong", {}, "Corrective action"),
          finding.due_date ? h("span", { class: "due" }, ` due ${formatDateText(finding.due_date)}`) : null,
          finding.corrective_action ? `: ${finding.corrective_action}` : null,
        )
      : null,
  );
}

function formatDateText(value) {
  const formatted = formatDate(value);
  return typeof formatted === "string" ? formatted : value;
}
