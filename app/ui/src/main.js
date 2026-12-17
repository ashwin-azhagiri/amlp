// App entry: picks the data source, wires routes to pages, and renders the shell.
// To add a page: create src/views/<name>.js exporting `title` and
// `render({ client, getExport, refreshData, mode, params, query, container })`, then add a route.

import { createClientFromUrl, getOperatorSession, onOperatorSessionChange } from "./api/index.js";
import { startRouter } from "./router.js";
import { h, mount } from "./ui/dom.js";
import { empty } from "./ui/states.js";
import * as queue from "./views/queue.js";
import * as site from "./views/site.js";
import * as map from "./views/map.js";
import * as charts from "./views/charts.js";
import * as admin from "./views/admin.js";

const ROUTES = [
  { pattern: /^\/queue$/, nav: "queue", view: queue },
  { pattern: /^\/sites$/, nav: "sites", view: site },
  { pattern: /^\/sites\/([^/]+)$/, nav: "sites", view: site },
  { pattern: /^\/map$/, nav: "map", view: map },
  { pattern: /^\/charts$/, nav: "charts", view: charts },
  { pattern: /^\/admin$/, nav: "admin", view: admin },
];

const NAV = [
  { id: "queue", href: "#/queue", label: "Review queue" },
  { id: "sites", href: "#/sites", label: "Site lookup" },
  { id: "map", href: "#/map", label: "Map" },
  { id: "charts", href: "#/charts", label: "Charts" },
];

const { client, mode, scenario } = createClientFromUrl();

// The export feeds the header, site lookup, map, charts and admin page; fetch
// it once and reuse it until refreshData() drops it.
let exportPromise = null;
function getExport() {
  exportPromise ??= client.exportSites().catch((error) => {
    exportPromise = null;
    throw error;
  });
  return exportPromise;
}

// After an operator publishes or restores a snapshot, drop the cached export
// so every page (and the header) loads the new data.
function refreshData() {
  exportPromise = null;
  showDataAsOf();
}

function shell() {
  const navLinks = NAV.map((item) => h("a", { href: item.href, dataset: { nav: item.id } }, item.label));
  const main = h("main", { id: "main", tabindex: "-1" });
  const banner =
    mode !== "mock"
      ? null
      : scenario === "colorado"
        ? h("p", { class: "mode-banner" }, "Colorado November 8, 2026 snapshot, loaded from a local copy. Not connected to the live service.")
        : h("p", { class: "mode-banner" }, `Demo data (${scenario} scenario). Not connected to the live service.`);
  mount(
    document.body,
    h("a", { href: "#main", class: "skip-link" }, "Skip to content"),
    banner,
    h(
      "header",
      { class: "app-header" },
      h("a", { href: "#/queue", class: "brand" }, "Colorado Orphan Site Review"),
      h("nav", { class: "app-nav", "aria-label": "Main" }, navLinks),
      h("span", { class: "header-meta" }, dataAsOf, adminLink),
    ),
    main,
  );
  return { main, navLinks };
}

// "Data as of" in the header, from the active snapshot in the export.
const dataAsOf = h("span", { class: "data-as-of muted" });
function showDataAsOf() {
  getExport().then(
    (data) => {
      dataAsOf.replaceChildren(`Data as of ${data.gis_as_of ?? "unknown date"} · `, h("code", { title: "Active snapshot" }, data.snapshot_id));
    },
    () => dataAsOf.replaceChildren(),
  );
}

// Viewers see a quiet "Operator sign-in" link; a signed-in operator sees "Admin".
const adminLink = h("a", { href: "#/admin", class: "admin-link", dataset: { nav: "admin" } });
function showAdminLink(session) {
  adminLink.textContent = session ? `Admin (${session.username})` : "Operator sign-in";
}
showAdminLink(getOperatorSession());
onOperatorSessionChange(showAdminLink);

const { main, navLinks } = shell();
navLinks.push(adminLink);
showDataAsOf();

// "/" jumps to site lookup from anywhere, unless the reviewer is typing.
addEventListener("keydown", (event) => {
  if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey) return;
  if (event.target.closest?.("input, select, textarea")) return;
  event.preventDefault();
  const focusSearch = () => main.querySelector('form.search input[type="search"]')?.focus();
  if (location.hash.startsWith("#/sites")) focusSearch();
  else {
    addEventListener("hashchange", () => requestAnimationFrame(focusSearch), { once: true });
    location.hash = "#/sites";
  }
});

startRouter(ROUTES, ({ route, params, query }) => {
  for (const link of navLinks) {
    const active = route?.nav === link.dataset.nav;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  main.replaceChildren();
  if (!route) {
    main.append(empty("That page does not exist."), h("p", {}, h("a", { href: "#/queue" }, "Go to the review queue")));
    document.title = "Not found · Orphan Site Review";
    return;
  }
  route.view.render({ client, getExport, refreshData, mode, params, query, container: main });
  document.title = `${params[0] ? `Site ${params[0]}` : route.view.title} · Orphan Site Review`;
  main.focus({ preventScroll: true });
});
