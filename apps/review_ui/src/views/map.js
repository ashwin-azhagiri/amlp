// Map of the site export. Sites without one unambiguous GIS point stay off the
// map but are listed below it, so nothing silently disappears.

import { h } from "../ui/dom.js";
import { categoryBadge, CATEGORIES, siteLink } from "../ui/format.js";
import { empty, loadInto } from "../ui/states.js";
import { replaceQuery } from "../router.js";

export const title = "Map";

const COLORS = { High: "#c0362c", Medium: "#d98a00", Low: "#2f8a4c", none: "#7a7f87" };
const COLORADO = [[36.99, -109.06], [41.0, -102.04]];

export function render({ getExport, query, container }) {
  const body = h("div", { class: "results" });
  container.append(
    h("header", { class: "page-header" }, h("h1", {}, title), h("p", { class: "muted" }, "Open sites in the active snapshot. Click a point for its details.")),
    body,
  );
  loadInto(body, async () => mapView(await getExport(), query), { message: "Loading sites…" });
}

function mapView(data, query) {
  if (typeof window.L === "undefined") {
    return empty("The map library did not load. The site list and search still work.");
  }
  const colorBy = query.get("color") === "official" ? "official" : "model";
  const field = colorBy === "official" ? "official_category" : "predicted_category";
  const pinned = data.items.filter((site) => site.coordinates);
  const unpinned = data.items.filter((site) => !site.coordinates);

  const mapEl = h("div", { class: "map", role: "region", "aria-label": "Map of open sites" });
  const controls = h(
    "fieldset",
    { class: "map-controls" },
    h("legend", {}, "Color by"),
    ["model", "official"].map((mode) =>
      h(
        "label",
        {},
        h("input", {
          type: "radio",
          name: "color",
          value: mode,
          checked: mode === colorBy,
          onChange() {
            query.set("color", mode);
            replaceQuery(query);
            dispatchEvent(new HashChangeEvent("hashchange"));
          },
        }),
        mode === "model" ? " Model suggestion" : " Official priority",
      ),
    ),
    h("span", { class: "legend" }, [...CATEGORIES, null].map((c) => h("span", { class: "legend-item" }, h("i", { style: `background:${COLORS[c ?? "none"]}` }), c ?? "None"))),
  );

  // Leaflet needs the element in the document, with a size, before it can fit
  // the bounds. The content is mounted right after this function returns.
  requestAnimationFrame(() => {
    if (!mapEl.isConnected) return;
    const map = L.map(mapEl, { preferCanvas: true });
    map.fitBounds(COLORADO);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    for (const site of pinned) {
      const category = site[field];
      L.circleMarker([site.coordinates.latitude, site.coordinates.longitude], {
        radius: 4,
        weight: 0.5,
        color: "#1b1f24",
        fillColor: COLORS[category ?? "none"],
        fillOpacity: 0.9,
      })
        .bindPopup(() => popup(site))
        .addTo(map);
    }
  });

  return [
    controls,
    mapEl,
    h("p", { class: "summary" }, `${pinned.length} sites on the map · ${unpinned.length} without a single map point`),
    unpinned.length
      ? h(
          "details",
          { class: "unpinned" },
          h("summary", {}, `Sites not shown on the map (${unpinned.length})`),
          h("ul", { class: "match-list" }, unpinned.map((site) => h("li", {}, siteLink(site.location_id), " ", categoryBadge(site.predicted_category, "model")))),
        )
      : null,
  ];
}

function popup(site) {
  return h(
    "div",
    { class: "popup" },
    h("strong", {}, "Site ", siteLink(site.location_id)),
    h("div", {}, categoryBadge(site.official_category, "official")),
    h("div", {}, categoryBadge(site.predicted_category, "model")),
  );
}
