// Map of the site export. Sites without one unambiguous GIS point stay off the
// map but are listed below it, so nothing silently disappears.
//
// Brings over the published Colorado Orphaned Well Map (archives/prototypes/orphan_well_map_project):
// county outlines with hover counts and click-to-filter, a county filter,
// "Group nearby points" clustering with category donuts, a model-vs-official
// color mode, summary tiles, basemap choice and search suggestions. Settings
// live in the URL (#/map?color=agree&county=Weld&base=satellite&cluster=1).

import { h, mount } from "../ui/dom.js";
import { categoryBadge, CATEGORIES, siteLink } from "../ui/format.js";
import { empty, loadInto } from "../ui/states.js";
import { replaceQuery } from "../router.js";
import { searchSites } from "../ui/search.js";
import { siteCard } from "../ui/sitecard.js";

export const title = "Map";

const COLORS = { High: "#c0362c", Medium: "#d98a00", Low: "#2f8a4c", none: "#7a7f87" };
const RANK = { Low: 0, Medium: 1, High: 2 };

const MODES = {
  model: {
    label: "Model suggestion",
    key: (s) => s.predicted_category ?? "none",
    cats: [...CATEGORIES.map((c) => [c, c, COLORS[c]]), ["none", "None", COLORS.none]],
  },
  official: {
    label: "Official priority",
    key: (s) => s.official_category ?? "none",
    cats: [...CATEGORIES.map((c) => [c, c, COLORS[c]]), ["none", "Not published", COLORS.none]],
  },
  agree: {
    label: "Model vs. official",
    key: (s) =>
      !s.official_category || !s.predicted_category
        ? "none"
        : s.official_category === s.predicted_category
          ? "match"
          : RANK[s.predicted_category] < RANK[s.official_category]
            ? "under"
            : "over",
    cats: [
      ["match", "Matches official", "#3f73b5"],
      ["under", "Model lower (review)", "#c0362c"],
      ["over", "Model higher", "#d98a00"],
      ["none", "Not ranked / no prediction", COLORS.none],
    ],
  },
};

const BASEMAPS = {
  streets: {
    label: "Streets",
    url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    options: { maxZoom: 18, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' },
  },
  satellite: {
    label: "Satellite",
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    options: { maxZoom: 18, attribution: "Imagery &copy; Esri, Maxar, Earthstar Geographics, and the GIS User Community" },
  },
  topo: {
    label: "Topographic",
    url: "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
    options: {
      maxZoom: 17,
      attribution: 'Map data &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, SRTM | Style &copy; <a href="https://opentopomap.org">OpenTopoMap</a> (CC-BY-SA)',
    },
  },
  none: { label: "Counties only (no tiles)", url: null },
};

const COLORADO = [[36.99, -109.06], [41.0, -102.04]];
const COUNTIES_URL = new URL("../../data/co_counties.geojson", import.meta.url);
let countiesPromise = null;
const loadCounties = () =>
  (countiesPromise ??= fetch(COUNTIES_URL).then((r) => (r.ok ? r.json() : null)).catch(() => null));

const fmt = (n) => n.toLocaleString();

export function render({ client, getExport, query, container }) {
  const body = h("div", { class: "results" });
  container.append(
    h(
      "header",
      { class: "page-header" },
      h("h1", {}, title),
      h("p", { class: "muted" }, "Open sites in the active snapshot. Hover a point or county for counts, click a point for its name, API and well details, or click a county to filter to it."),
      h("p", { class: "hint", id: "map-keyboard-hint" }, "Using a keyboard or screen reader? Map points cannot be reached with Tab. Use Find below to open a site on the map, or ", h("a", { href: "#/sites" }, "Site lookup"), " and the ", h("a", { href: "#/queue?filter=all" }, "site list"), " for the same information."),
    ),
    body,
  );
  loadInto(body, async () => mapView(await getExport(), await loadCounties(), query, client), { message: "Loading sites…" });
}

function mapView(data, counties, query, client) {
  if (typeof window.L === "undefined") {
    return empty("The map library did not load. The site list and search still work.");
  }
  const modeId = MODES[query.get("color")] ? query.get("color") : "model";
  const mode = MODES[modeId];
  const colorOf = Object.fromEntries(mode.cats.map(([key, , color]) => [key, color]));
  const baseId = BASEMAPS[query.get("base")] ? query.get("base") : "streets";
  const clusterOn = query.get("cluster") === "1" && typeof L.markerClusterGroup === "function";
  const countyNames = [...new Set(data.items.map((s) => s.county).filter(Boolean))].sort();
  let county = countyNames.includes(query.get("county")) ? query.get("county") : null;

  const allPinned = data.items.filter((site) => site.coordinates);
  const unpinned = data.items.filter((site) => !site.coordinates);
  const hidden = new Set((query.get("hide") ?? "").split(",").filter((key) => key in colorOf));
  const keyOf = (site) => mode.key(site);
  const inCounty = (site) => !county || site.county === county;

  const pinnedPerCounty = new Map();
  for (const site of allPinned) if (site.county) pinnedPerCounty.set(site.county, (pinnedPerCounty.get(site.county) ?? 0) + 1);

  // ---- elements ----
  const mapEl = h("div", { class: "map", role: "region", "aria-label": "Map of open sites", "aria-describedby": "map-keyboard-hint" });
  const cardSlot = h("div", { class: "site-card-slot" });
  const tip = h("div", { class: "map-tip", role: "presentation" });
  const mapWrap = h("div", { class: `map-wrap base-${baseId}` }, mapEl, cardSlot, tip);
  const tiles = h("div", { class: "map-tiles", "aria-live": "polite" });
  const status = h("p", { class: "summary", "aria-live": "polite" });
  const findHint = h("span", { class: "hint" });
  const suggestions = h("datalist", { id: "map-find-suggestions" });

  let map = null;
  let pointLayer = null;
  let countyLayer = null;
  let selected = null;
  const markers = new Map();
  const checkboxes = new Map();
  const countLabels = new Map();

  function setQuery(changes, { rerender = false } = {}) {
    for (const [key, value] of Object.entries(changes)) {
      if (value) query.set(key, value);
      else query.delete(key);
    }
    replaceQuery(query);
    if (rerender) dispatchEvent(new HashChangeEvent("hashchange"));
  }

  // ---- details card ----
  function closeCard() {
    cardSlot.replaceChildren();
    selected?.setStyle({ weight: 0.5, radius: 4 });
    selected = null;
  }
  function openCard(site, marker) {
    closeCard();
    selected = marker ?? null;
    selected?.setStyle({ weight: 2.5, radius: 7 });
    selected?.bringToFront?.();
    cardSlot.replaceChildren(siteCard(site, { client, onClose: closeCard }));
  }

  // ---- hover tip (counties and clusters) ----
  function showTip(event, ...content) {
    mount(tip, ...content);
    tip.style.display = "block";
    const box = mapWrap.getBoundingClientRect();
    let x = event.originalEvent.clientX - box.left + 14;
    let y = event.originalEvent.clientY - box.top + 14;
    if (x + 240 > box.width) x -= 260;
    if (y + 110 > box.height) y -= 120;
    tip.style.left = `${x}px`;
    tip.style.top = `${y}px`;
  }
  const hideTip = () => { tip.style.display = "none"; };

  // ---- drawing ----
  function visibleSites() {
    return allPinned.filter((site) => inCounty(site) && !hidden.has(keyOf(site)));
  }

  function updateCounts() {
    const scope = allPinned.filter(inCounty);
    const counts = new Map(mode.cats.map(([key]) => [key, 0]));
    for (const site of scope) counts.set(keyOf(site), counts.get(keyOf(site)) + 1);
    for (const [key, label] of countLabels) label.textContent = ` (${fmt(counts.get(key) ?? 0)})`;

    const visible = visibleSites();
    status.textContent = `${fmt(visible.length)} of ${fmt(scope.length)} sites on the map${county ? ` in ${county} County` : ""} · ${fmt(unpinned.length)} without a single map point`;

    const inScope = data.items.filter(inCounty);
    const wellsLeft = inScope.reduce((sum, s) => sum + (s.remaining_wells ?? 0), 0);
    const countyCount = new Set(visible.map((s) => s.county).filter(Boolean)).size;
    mount(
      tiles,
      [
        [fmt(visible.length), "sites shown"],
        [fmt(visible.filter((s) => s.official_category === "High").length), "official High"],
        [fmt(visible.filter((s) => s.predicted_category === "High").length), "model High"],
        [fmt(wellsLeft), county ? "wells left to plug in county" : "wells left to plug"],
        [fmt(countyCount), countyCount === 1 ? "county" : "counties"],
      ].map(([value, label]) => h("div", { class: "tile" }, h("div", { class: "v" }, value), h("div", { class: "l" }, label))),
    );
  }

  function draw() {
    if (!map) return;
    pointLayer?.remove();
    pointLayer = clusterOn
      ? L.markerClusterGroup({
          maxClusterRadius: (z) => (z < 9 ? 50 : z < 11 ? 35 : 20),
          disableClusteringAtZoom: 12,
          spiderfyOnMaxZoom: false,
          showCoverageOnHover: false,
          chunkedLoading: true,
          iconCreateFunction: clusterIcon,
        })
      : L.featureGroup();
    if (clusterOn) {
      pointLayer.on("clustermouseover", (event) => {
        const children = event.layer.getAllChildMarkers();
        showTip(event, h("b", {}, `${fmt(children.length)} sites`), h("div", { class: "muted" }, "Click to zoom in"));
      });
      pointLayer.on("clustermouseout", hideTip);
      pointLayer.on("clusterclick", hideTip);
    }
    const visible = new Set(visibleSites().map((s) => s.location_id));
    const layers = [];
    for (const [id, marker] of markers) if (visible.has(id)) layers.push(marker);
    if (clusterOn) pointLayer.addLayers(layers);
    else for (const marker of layers) pointLayer.addLayer(marker);
    pointLayer.addTo(map);
    updateCounts();
  }

  function clusterIcon(cluster) {
    const children = cluster.getAllChildMarkers();
    const n = children.length;
    const counts = {};
    for (const m of children) counts[m.options.cat] = (counts[m.options.cat] ?? 0) + 1;
    const size = n < 10 ? 30 : n < 50 ? 38 : n < 200 ? 46 : 56;
    const r = size / 2 - 3;
    const w = n < 10 ? 5 : 6;
    const circumference = 2 * Math.PI * (r - w / 2);
    let offset = 0;
    let arcs = "";
    for (const [key] of mode.cats) {
      const v = counts[key];
      if (!v) continue;
      const len = (circumference * v) / n;
      arcs += `<circle r="${r - w / 2}" cx="${size / 2}" cy="${size / 2}" fill="none" stroke="${colorOf[key]}" stroke-width="${w}" stroke-dasharray="${len} ${circumference - len}" stroke-dashoffset="${-offset}" transform="rotate(-90 ${size / 2} ${size / 2})"/>`;
      offset += len;
    }
    const svg = `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" aria-hidden="true"><circle r="${r}" cx="${size / 2}" cy="${size / 2}" fill="#fff" stroke="#1b1f24" stroke-opacity=".25" stroke-width="1"/>${arcs}<text x="50%" y="50%" text-anchor="middle" dominant-baseline="central" font-size="${n < 1000 ? 12 : 11}" font-weight="600" fill="#1b1f24">${n}</text></svg>`;
    return L.divIcon({ html: `<div class="cluster-donut" style="width:${size}px;height:${size}px" aria-label="${n} sites">${svg}</div>`, className: "", iconSize: [size, size] });
  }

  function setCounty(name, { zoom = true } = {}) {
    county = name || null;
    setQuery({ county });
    countySelect.value = county ?? "";
    closeCard();
    draw();
    countyLayer?.setStyle(countyStyle);
    if (zoom && map) {
      const scope = allPinned.filter(inCounty);
      if (county && scope.length) map.fitBounds(L.latLngBounds(scope.map((s) => [s.coordinates.latitude, s.coordinates.longitude])).pad(0.25), { maxZoom: 11 });
      else map.fitBounds(COLORADO);
    }
  }

  function countyStyle(feature) {
    const active = county && feature.properties.name === county;
    return {
      color: active ? "#1b1f24" : "#6b7178",
      weight: active ? 2 : 0.8,
      fillColor: baseId === "none" ? "#eef0f2" : "#ffffff",
      fillOpacity: baseId === "none" ? 1 : active ? 0.08 : 0,
    };
  }

  function toggle(key, show) {
    if (show) hidden.delete(key);
    else hidden.add(key);
    setQuery({ hide: hidden.size ? [...hidden].join(",") : null });
    draw();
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
    if (!inCounty(site)) setCounty(null, { zoom: false });
    const key = keyOf(site);
    if (hidden.has(key)) {
      hidden.delete(key);
      setQuery({ hide: hidden.size ? [...hidden].join(",") : null });
      const box = checkboxes.get(key);
      if (box) box.checked = true;
      draw();
    }
    findHint.textContent = "";
    const reveal = () => {
      map.setView(marker.getLatLng(), Math.max(map.getZoom(), 12));
      openCard(site, marker);
    };
    if (clusterOn && pointLayer?.zoomToShowLayer) pointLayer.zoomToShowLayer(marker, reveal);
    else reveal();
  }

  // ---- controls ----
  const select = (label, options, value, onChange, attrs = {}) =>
    h(
      "label",
      { class: "field" },
      h("span", {}, label),
      h("select", { ...attrs, onChange: (event) => onChange(event.target.value) },
        options.map(([v, text]) => h("option", { value: v, selected: v === value }, text))),
    );

  const countySelect = h(
    "select",
    { name: "county", onChange: (event) => setCounty(event.target.value) },
    h("option", { value: "" }, "All counties"),
    countyNames.map((name) => h("option", { value: name, selected: name === county }, `${name} (${fmt(pinnedPerCounty.get(name) ?? 0)})`)),
  );

  const findInput = h("input", {
    name: "site",
    type: "search",
    list: "map-find-suggestions",
    autocomplete: "off",
    placeholder: "Find ID, site name or well API",
    value: query.get("site") ?? "",
    onInput(event) {
      const text = event.target.value.trim();
      mount(
        suggestions,
        text.length < 2
          ? []
          : searchSites(data.items, text).slice(0, 8).map(({ site, api }) =>
              h("option", { value: `${site.location_id} · ${site.site_name ?? "Unnamed site"}${api ? ` · ${api}` : ""}` })),
      );
    },
  });

  const controls = h(
    "div",
    { class: "map-toolbar" },
    h(
      "div",
      { class: "map-selects" },
      select("Color by", Object.entries(MODES).map(([id, m]) => [id, m.label]), modeId, (value) =>
        setQuery({ color: value === "model" ? null : value, hide: null }, { rerender: true }), { name: "color" }),
      h("label", { class: "field" }, h("span", {}, "County"), countySelect),
      select("Basemap", Object.entries(BASEMAPS).map(([id, b]) => [id, b.label]), baseId, (value) =>
        setQuery({ base: value === "streets" ? null : value }, { rerender: true }), { name: "base" }),
      h(
        "label",
        { class: "chk" },
        h("input", {
          type: "checkbox",
          name: "cluster",
          checked: clusterOn,
          onChange: (event) => setQuery({ cluster: event.target.checked ? "1" : null }, { rerender: true }),
        }),
        " Group nearby points",
      ),
    ),
    h(
      "fieldset",
      { class: "map-controls legend" },
      h("legend", {}, "Show"),
      mode.cats.map(([key, label, color]) => {
        const box = h("input", { type: "checkbox", checked: !hidden.has(key), onChange: (event) => toggle(key, event.target.checked) });
        const count = h("span", { class: "legend-count" });
        checkboxes.set(key, box);
        countLabels.set(key, count);
        return h("label", { class: "legend-item" }, box, h("i", { style: `background:${color}` }), label, count);
      }),
    ),
    h(
      "form",
      {
        class: "map-find",
        role: "search",
        onSubmit(event) {
          event.preventDefault();
          // A picked suggestion starts with the Location ID ("159818 · WRS A 1").
          const text = findInput.value.trim().replace(/^(\d{1,12}) · .*$/, "$1");
          if (!text) {
            findHint.textContent = "Type a Location ID, site name or well API.";
            return;
          }
          const best = /^[0-9]{1,12}$/.test(text) ? null : searchSites(data.items, text)[0];
          const value = best ? best.site.location_id : text;
          if (!best && !/^[0-9]{1,12}$/.test(text)) {
            findHint.textContent = `No open site matches “${text}”.`;
            return;
          }
          setQuery({ site: value });
          focusSite(value);
        },
      },
      h("label", {}, h("span", { class: "visually-hidden" }, "Find a site on the map by Location ID, site name or well API"), findInput),
      suggestions,
      h("button", { type: "submit" }, "Find"),
      findHint,
    ),
  );

  // Leaflet needs the element in the document, with a size, before it can fit
  // the bounds. The content is mounted right after this function returns.
  requestAnimationFrame(() => {
    if (!mapEl.isConnected) return;
    map = L.map(mapEl, { preferCanvas: true });
    map.on("click", closeCard);
    mapWrap.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closeCard();
    });
    map.fitBounds(COLORADO);
    const base = BASEMAPS[baseId];
    // OpenStreetMap blocks tile requests without a Referer, and the server's
    // no-referrer policy drops it. Send the origin only, for tiles only.
    if (base.url) L.tileLayer(base.url, { ...base.options, referrerPolicy: "strict-origin" }).addTo(map);
    else map.attributionControl.addAttribution("County outlines: U.S. Census Bureau");

    if (counties) {
      countyLayer = L.geoJSON(counties, {
        style: countyStyle,
        onEachFeature: (feature, layer) => {
          const name = feature.properties.name;
          layer.on("mousemove", (event) =>
            showTip(event, h("b", {}, `${name} County`), h("div", { class: "muted" }, `${fmt(pinnedPerCounty.get(name) ?? 0)} sites on the map · click to filter`)));
          layer.on("mouseout", hideTip);
          layer.on("click", (event) => {
            L.DomEvent.stopPropagation(event);
            setCounty(county === name ? null : name);
          });
        },
      }).addTo(map);
    }

    for (const site of allPinned) {
      const key = keyOf(site);
      const marker = L.circleMarker([site.coordinates.latitude, site.coordinates.longitude], {
        radius: 4,
        weight: 0.5,
        color: "#1b1f24",
        fillColor: colorOf[key],
        fillOpacity: 0.9,
        cat: key,
      })
        // Leaflet parses string content as HTML; an element keeps names from the
        // uploaded ECMC files as plain text.
        .bindTooltip(() => markerLabel(site), { direction: "top", offset: [0, -4] })
        .on("click", (event) => {
          L.DomEvent.stopPropagation(event);
          openCard(site, event.target);
        });
      markers.set(site.location_id, marker);
    }
    draw();
    if (county) setCounty(county);
    const wanted = query.get("site");
    if (wanted) focusSite(wanted);
  });

  updateCounts();
  return [
    controls,
    tiles,
    mapWrap,
    status,
    unpinned.length
      ? h(
          "details",
          { class: "unpinned" },
          h("summary", {}, `Sites not shown on the map (${unpinned.length})`),
          h("ul", { class: "match-list" }, unpinned.map((site) => h("li", {}, siteLink(site.location_id), site.site_name ? ` ${site.site_name} ` : " ", categoryBadge(site.predicted_category, "model")))),
        )
      : null,
  ];
}

/** Hover label for a map point, built as text so source values cannot inject markup. */
export function markerLabel(site) {
  return h("span", {}, `Site ${site.location_id}${site.site_name ? ` · ${site.site_name}` : ""}${site.county ? ` · ${site.county}` : ""}`);
}
