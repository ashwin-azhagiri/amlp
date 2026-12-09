// Details card for one site, opened by clicking a point on the map: name, API,
// location, county, operator and well status, with quick actions.
// Name, county and APIs come from the site summary; the per-well operator and
// status come from the prediction response (sam/site-details), loaded on open.

import { h, mount } from "./dom.js";
import { categoryBadge, formatLatLong, formatWells, formatWellStatus } from "./format.js";

async function copy(text, button) {
  const original = button.textContent;
  try {
    await navigator.clipboard.writeText(text);
    button.textContent = "Copied";
  } catch {
    button.textContent = "Copy failed";
  }
  setTimeout(() => { button.textContent = original; }, 1500);
}

function row(label, value) {
  return value === undefined ? null : [h("dt", {}, label), h("dd", {}, value)];
}

const unknown = (text) => h("span", { class: "unknown" }, text);

export function siteCard(site, { client, onClose } = {}) {
  const apis = site.well_apis ?? [];
  const point = site.coordinates;
  const detailsHash = `#/sites/${encodeURIComponent(site.location_id)}`;
  const shareUrl = `${location.origin}${location.pathname}${location.search}${detailsHash}`;

  const operator = h("dd", {}, unknown("Loading…"));
  const status = h("dd", {}, unknown("Loading…"));
  const wellList = h("div");

  if (client) {
    client.getPrediction(site.location_id).then(
      (prediction) => {
        const wells = prediction.wells;
        if (!Array.isArray(wells)) {
          mount(operator, unknown("Not provided by this data source"));
          mount(status, unknown("Not provided by this data source"));
          return;
        }
        const first = wells[0];
        mount(operator, first ? (first.operator ?? unknown("Not recorded")) : unknown("No linked well"));
        mount(status, first ? formatWellStatus(first.status) : unknown("No linked well"));
        if (wells.length > 1) {
          mount(
            wellList,
            h(
              "details",
              { class: "site-card-wells" },
              h("summary", {}, `All ${wells.length} wells`),
              h("ul", {}, wells.map((well) =>
                h("li", {}, h("code", {}, well.api), " ", well.well_name ?? "", h("span", { class: "muted" }, " · "), formatWellStatus(well.status)))),
            ),
          );
        }
      },
      () => {
        mount(operator, unknown("Could not load"));
        mount(status, unknown("Could not load"));
      },
    );
  }

  const copyCoords = point
    ? h("button", { type: "button", class: "secondary", onClick: (event) => copy(formatLatLong(point.latitude, point.longitude), event.currentTarget) }, "Copy lat/long")
    : null;

  return h(
    "aside",
    { class: "site-card", role: "dialog", "aria-label": `Site ${site.location_id}` },
    h(
      "header",
      { class: "site-card-head" },
      h("h2", {}, site.site_name ?? `Site ${site.location_id}`),
      h("button", { type: "button", class: "icon-button", "aria-label": "Close", title: "Close", onClick: () => onClose?.() }, "×"),
    ),
    h(
      "p",
      { class: "site-card-sub" },
      apis.length ? `API ${apis[0]}` : "No well API linked",
      apis.length > 1 ? ` +${apis.length - 1} more` : "",
      ` · Location ID ${site.location_id}`,
    ),
    h("div", { class: "site-card-badges" }, categoryBadge(site.official_category, "official"), categoryBadge(site.predicted_category, "model")),
    h(
      "div",
      { class: "site-card-actions" },
      h("a", { href: detailsHash, class: "button primary" }, "Open details"),
      point
        ? h("a", {
            class: "button secondary",
            href: `https://www.google.com/maps/dir/?api=1&destination=${point.latitude},${point.longitude}`,
            target: "_blank",
            rel: "noopener noreferrer",
          }, "Directions")
        : null,
      copyCoords,
      h("button", { type: "button", class: "secondary", onClick: (event) => copy(shareUrl, event.currentTarget) }, "Share link"),
    ),
    h(
      "dl",
      { class: "site-card-facts" },
      row("Lat / Long", point ? formatLatLong(point.latitude, point.longitude) : unknown("No single map point")),
      row("County", site.county ? `${site.county}, ${site.state ?? "Colorado"}` : site.county === null ? unknown("Not recorded") : undefined),
      [h("dt", {}, "Operator"), operator],
      [h("dt", {}, "Well status"), status],
      row("Remaining wells", formatWells(site.remaining_wells)),
    ),
    wellList,
  );
}
