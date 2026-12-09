// Charts built locally from the site export (API.md: the frontend groups and
// charts these rows without backend changes per chart). Plain HTML bars, with
// the numbers always written out.

import { h } from "../ui/dom.js";
import { CATEGORIES, REVIEW_REASON_LABELS } from "../ui/format.js";
import { loadInto } from "../ui/states.js";
import { sitesLink, wellBucket } from "../ui/filters.js";

export { wellBucket };

export const title = "Charts";

const CATEGORY_KEYS = [...CATEGORIES, null];
const label = (category) => category ?? "None";
const key = (category) => category ?? "none";

export function render({ getExport, container }) {
  const body = h("div", { class: "results" });
  container.append(
    h("header", { class: "page-header" }, h("h1", {}, title), h("p", { class: "muted" }, "Click any bar or count to see the sites behind it.")),
    body,
  );
  loadInto(body, async () => charts(await getExport()), { message: "Loading sites…" });
}

export function summarize(items) {
  const count = (fn) => {
    const counts = new Map();
    for (const item of items) {
      const key = fn(item);
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    return counts;
  };
  const agreement = new Map();
  for (const official of CATEGORY_KEYS) for (const model of CATEGORY_KEYS) agreement.set(`${official}|${model}`, 0);
  for (const site of items) {
    const key = `${site.official_category}|${site.predicted_category}`;
    agreement.set(key, agreement.get(key) + 1);
  }
  const reasons = new Map(Object.keys(REVIEW_REASON_LABELS).map((reason) => [reason, 0]));
  for (const site of items) for (const reason of site.review_reasons) reasons.set(reason, (reasons.get(reason) ?? 0) + 1);

  return {
    total: items.length,
    byModel: count((site) => site.predicted_category),
    byOfficial: count((site) => site.official_category),
    agreement,
    reasons,
    wells: count((site) => wellBucket(site.remaining_wells)),
    pinned: items.filter((site) => site.coordinates).length,
  };
}

function charts(data) {
  const s = summarize(data.items);
  return [
    h(
      "p",
      { class: "summary" },
      `${s.total} open sites · ${s.pinned} with a map point · snapshot `,
      h("code", {}, data.snapshot_id),
      ` · GIS as of ${data.gis_as_of}`,
      data.inspections_as_of ? ` · inspections as of ${data.inspections_as_of}` : " · inspection date not recorded",
    ),
    h(
      "div",
      { class: "chart-grid" },
      barChart("Model suggestion", CATEGORY_KEYS.map((c) => [label(c), s.byModel.get(c) ?? 0, label(c), { model: key(c) }]), s.total),
      barChart("Official priority", CATEGORY_KEYS.map((c) => [label(c), s.byOfficial.get(c) ?? 0, label(c), { official: key(c) }]), s.total),
      barChart("Review reasons", [...s.reasons].map(([reason, n]) => [REVIEW_REASON_LABELS[reason], n, null, { reason }]), s.total),
      barChart("Remaining wells", ["0", "1", "2–5", "6+", "Unknown"].map((b) => [b, s.wells.get(b) ?? 0, null, { wells: b }]), s.total),
    ),
    agreementTable(s),
  ];
}

function barChart(heading, rows, total) {
  const max = Math.max(1, ...rows.map(([, n]) => n));
  return h(
    "figure",
    { class: "chart" },
    h("figcaption", {}, heading),
    h(
      "div",
      { class: "bars" },
      rows.map(([name, n, category, filters]) =>
        h(
          n > 0 ? "a" : "div",
          {
            class: "bar-row",
            href: n > 0 ? sitesLink(filters) : null,
            title: n > 0 ? `Show the ${n} site${n === 1 ? "" : "s"}: ${heading} = ${name}` : null,
          },
          h("span", { class: "bar-label" }, name),
          h(
            "span",
            { class: "bar-track" },
            h("span", { class: `bar-fill${category ? ` cat-${category.toLowerCase()}` : ""}`, style: `width:${(n / max) * 100}%` }),
          ),
          h("span", { class: "bar-value" }, `${n}`, total ? h("span", { class: "muted" }, ` (${Math.round((n / total) * 100)}%)`) : null),
        ),
      ),
    ),
  );
}

function agreementTable(s) {
  return h(
    "figure",
    { class: "chart wide" },
    h("figcaption", {}, "Official priority vs. model suggestion (site counts)"),
    h("p", { class: "muted hint-line" }, "Click a count to list those sites."),
    h(
      "div",
      { class: "table-wrap" },
      h(
        "table",
        { class: "data-table agreement" },
        h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Official ↓ / Model →"), CATEGORY_KEYS.map((c) => h("th", { scope: "col", class: "num" }, label(c))))),
        h(
          "tbody",
          {},
          CATEGORY_KEYS.map((official) =>
            h(
              "tr",
              {},
              h("th", { scope: "row" }, label(official)),
              CATEGORY_KEYS.map((model) => {
                const n = s.agreement.get(`${official}|${model}`);
                const match = official !== null && official === model;
                const text = n > 0
                  ? h("a", { href: sitesLink({ official: key(official), model: key(model) }), title: `Show the ${n} site${n === 1 ? "" : "s"}: official ${label(official)}, model ${label(model)}` }, `${n}`)
                  : `${n}`;
                return h("td", { class: `num${match ? " match" : ""}` }, text);
              }),
            ),
          ),
        ),
      ),
    ),
    h(
      "p",
      { class: "muted" },
      "Most ranked sites were used to train the model, so agreement in this table overstates its accuracy. ",
      "See docs/MVP_RESULTS.md for the held-out test results.",
    ),
  );
}
