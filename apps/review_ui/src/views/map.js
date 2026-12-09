// Map of the site export. Sites without one unambiguous GIS point stay off the
// map but are listed below it, so nothing silently disappears.

import { h } from "../ui/dom.js";
import { categoryBadge, CATEGORIES, formatWells, siteLink } from "../ui/format.js";
import { empty, loadInto } from "../ui/states.js";
import { replaceQuery } from "../router.js";
import { searchSites } from "../ui/search.js";

export const title = "Map";

const COLORS = { High: "#c0362c", Medium: "#d98a00", Low: "#2f8a4c", none: "#7a7f87" };
const COLORADO = [[36.99, -109.06], [41.0, -102.04]];

export function render({ getExport, query, container }) {
  const body = h("div", { class: "results" });
  container.append(
    h("header", { class: "page-header" }, h("h1", {}, title), h("p", { class: "muted" }, "Open sites in the active snapshot. Hover a point for its ID, click it for details, or tick categories to show or hide them.")),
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
  const hidden = new Set((query.get("hide") ?? "").split(",").filter((key) => key in COLORS));
  const keyOf = (site) => site[field] ?? "none";

  const counts = new Map(Object.keys(COLORS).map((key) => [key, 0]));
  for (const site of pinned) counts.set(keyOf(site), counts.get(keyOf(site)) + 1);

  const mapEl = h("div", { class: "map", role: "region", "aria-label": "Map of open sites" });
  const status = h("p", { class: "summary", "aria-live": "polite" });
  const findHint = h("span", { class: "hint" });
  let map = null;
  const layers = new Map();
  const markers = new Map();

  function updateStatus() {
    const visible = pinned.filter((site) => !hidden.has(keyOf(site))).length;
    status.textContent = `${visible} of ${pinned.length} sites on the map · ${unpinned.length} without a single map point`;
  }

  function toggle(key, show) {
    if (show) hidden.delete(key);
    else hidden.add(key);
    if (hidden.size) query.set("hide", [...hidden].join(","));
    else query.delete("hide");
    replaceQuery(query);
    const layer = layers.get(key);
    if (map && layer) show ? layer.addTo(map) : layer.remove();
    updateStatus();
  }

  function focusSite(locationId) {
    const marker = markers.get(locationId);
    const site = data.items.find((item) => item.location_id === locationId);
    if (!site) {
      findHint.textContent = `No open site ${locationId} in this snapshot.`;
      return;
    }
    if (!marker) {
      findHint.replaceChildren("Site ", siteLink(locationId), " has no single map point, so it is not on the map.");
      return;
    }
    const key = keyOf(site);
    if (hidden.has(key)) {
      toggle(key, true);
      syncCheckbox(key);
    }
    findHint.textContent = "";
    map.setView(marker.getLatLng(), Math.max(map.getZoom(), 12));
    marker.openPopup();
  }

  const checkboxes = new Map();
  function syncCheckbox(key) {
    const box = checkboxes.get(key);
    if (box) box.checked = !hidden.has(key);
  }

  const controls = h(
    "div",
    { class: "map-toolbar" },
    h(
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
              query.delete("hide");
              replaceQuery(query);
              dispatchEvent(new HashChangeEvent("hashchange"));
            },
          }),
          mode === "model" ? " Model suggestion" : " Official priority",
        ),
      ),
    ),
    h(
      "fieldset",
      { class: "map-controls legend" },
      h("legend", {}, "Show"),
      [...CATEGORIES, null].map((c) => {
        const key = c ?? "none";
        const box = h("input", { type: "checkbox", checked: !hidden.has(key), onChange: (event) => toggle(key, event.target.checked) });
        checkboxes.set(key, box);
        return h(
          "label",
          { class: "legend-item" },
          box,
          h("i", { style: `background:${COLORS[key]}` }),
          `${c ?? (colorBy === "official" ? "Not published" : "None")} (${counts.get(key)})`,
        );
      }),
    ),
    h(
      "form",
      {
        class: "map-find",
        role: "search",
        onSubmit(event) {
          event.preventDefault();
          const text = event.target.elements.site.value.trim();
          if (!text) {
            findHint.textContent = "Type a Location ID, site name or well API.";
            return;
          }
          // Exact IDs go straight to the site; names and APIs use the best match.
          const best = /^[0-9]{1,12}$/.test(text) ? null : searchSites(data.items, text)[0];
          const value = best ? best.site.location_id : text;
          if (!best && !/^[0-9]{1,12}$/.test(text)) {
            findHint.textContent = `No open site matches “${text}”.`;
            return;
          }
          query.set("site", value);
          replaceQuery(query);
          focusSite(value);
        },
      },
      h("label", {}, h("span", { class: "visually-hidden" }, "Find a site on the map by Location ID, site name or well API"),
        h("input", { name: "site", type: "search", placeholder: "Find ID, site name or well API", value: query.get("site") ?? "" })),
      h("button", { type: "submit" }, "Find"),
      findHint,
    ),
  );

  // Leaflet needs the element in the document, with a size, before it can fit
  // the bounds. The content is mounted right after this function returns.
  requestAnimationFrame(() => {
    if (!mapEl.isConnected) return;
    map = L.map(mapEl, { preferCanvas: true });
    map.fitBounds(COLORADO);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    for (const key of Object.keys(COLORS)) layers.set(key, L.featureGroup());
    for (const site of pinned) {
      const key = keyOf(site);
      const marker = L.circleMarker([site.coordinates.latitude, site.coordinates.longitude], {
        radius: 4,
        weight: 0.5,
        color: "#1b1f24",
        fillColor: COLORS[key],
        fillOpacity: 0.9,
      })
        .bindTooltip(`Site ${site.location_id}${site.site_name ? ` · ${site.site_name}` : ""}`, { direction: "top", offset: [0, -4] })
        .bindPopup(() => popup(site))
        .addTo(layers.get(key));
      markers.set(site.location_id, marker);
    }
    for (const [key, layer] of layers) if (!hidden.has(key)) layer.addTo(map);
    const wanted = query.get("site");
    if (wanted) focusSite(wanted);
  });

  updateStatus();
  return [
    controls,
    mapEl,
    status,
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
    site.site_name ? h("div", { class: "site-name" }, site.site_name) : null,
    site.well_apis?.length ? h("div", { class: "muted" }, `Well API${site.well_apis.length > 1 ? "s" : ""}: ${site.well_apis.slice(0, 3).join(", ")}${site.well_apis.length > 3 ? ` +${site.well_apis.length - 3}` : ""}`) : null,
    h("div", {}, categoryBadge(site.official_category, "official")),
    h("div", {}, categoryBadge(site.predicted_category, "model")),
    h("div", { class: "muted" }, "Remaining wells: ", formatWells(site.remaining_wells)),
    h("a", { href: `#/sites/${encodeURIComponent(site.location_id)}`, class: "popup-open" }, "Open details →"),
  );
}
