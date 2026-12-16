// Interaction tests: render real pages with the Colorado mock, then click,
// type and select the way a reviewer would. Open tests/ui.html.

import { createApiClient } from "../src/api/client.js";
import { createMockFetch } from "../src/api/mock.js";
import { applyFilters, readFilters, sitesLink } from "../src/ui/filters.js";
import { browseContext } from "../src/ui/browse.js";
import { hasNames, searchSites } from "../src/ui/search.js";
import * as queue from "../src/views/queue.js";
import * as charts from "../src/views/charts.js";
import * as map from "../src/views/map.js";
import { markerLabel } from "../src/views/map.js";
import * as site from "../src/views/site.js";
import * as admin from "../src/views/admin.js";
import { getOperatorToken, setOperatorSession } from "../src/api/index.js";

const tests = [];
const test = (name, fn) => tests.push({ name, fn });
const assert = (ok, message) => { if (!ok) throw new Error(message); };
const equal = (a, e, m = "") => { if (JSON.stringify(a) !== JSON.stringify(e)) throw new Error(`${m} expected ${JSON.stringify(e)}, got ${JSON.stringify(a)}`); };

const loadColorado = () => fetch("../data/colorado_gis_2026_11_08.json").then((r) => r.json());
const client = createApiClient({ fetch: createMockFetch({ scenario: "colorado", loadColorado }) });
let exportPromise;
const getExport = () => (exportPromise ??= client.exportSites());

const stage = document.getElementById("stage");
async function until(check, message, timeout = 5000) {
  const start = performance.now();
  for (;;) {
    const value = check();
    if (value) return value;
    if (performance.now() - start > timeout) throw new Error(`Timed out: ${message}`);
    await new Promise((r) => setTimeout(r, 20));
  }
}
function page(view, hash, params = []) {
  history.replaceState(null, "", `${location.pathname}#${hash}`);
  const container = document.createElement("main");
  stage.replaceChildren(container);
  const query = new URLSearchParams(hash.split("?")[1] ?? "");
  view.render({ client, getExport, params, query, container });
  return container;
}
const rows = (c) => [...c.querySelectorAll("tbody tr")];
const summaryText = (c) => c.querySelector(".summary")?.textContent ?? "";

// Filters ---------------------------------------------------------------------

test("filters read from the URL and match categories, nulls and buckets", async () => {
  const { items } = await getExport();
  const f = readFilters(new URLSearchParams("model=High&official=none&bogus=1&wells=Unknown"));
  equal(f.model, "High"); equal(f.official, "none"); equal(f.wells, "Unknown");
  equal(applyFilters(items, readFilters(new URLSearchParams("official=none"))).length, 13);
  equal(applyFilters(items, readFilters(new URLSearchParams("pin=no"))).length, 197);
  // Well buckets: checked against the data itself, so the test holds whichever
  // remaining-wells source the snapshot uses.
  const ids = (list) => list.map((s) => s.location_id);
  equal(
    ids(applyFilters(items, readFilters(new URLSearchParams("wells=Unknown")))),
    ids(items.filter((s) => s.remaining_wells === null)),
    "Unknown bucket",
  );
  const twoToFive = applyFilters(items, readFilters(new URLSearchParams("wells=2–5")));
  assert(twoToFive.length > 0, "2–5 bucket is empty");
  equal(ids(twoToFive), ids(items.filter((s) => s.remaining_wells >= 2 && s.remaining_wells <= 5)), "2–5 bucket");
  equal(sitesLink({ model: "High", official: "Low" }), "#/queue?filter=all&model=High&official=Low");
});

// Queue -----------------------------------------------------------------------

test("queue: 50 rows at first, Show more and Show all add the rest", async () => {
  const c = page(queue, "/queue?filter=all");
  await until(() => rows(c).length, "queue rows");
  equal(rows(c).length, 50);
  assert(summaryText(c).startsWith("2263 of 2263"), summaryText(c));
  [...c.querySelectorAll(".more-row button")].find((b) => b.textContent.startsWith("Show 50")).click();
  equal(rows(c).length, 100);
  [...c.querySelectorAll(".more-row button")].find((b) => b.textContent === "Show all").click();
  equal(rows(c).length, 2263);
});

test("queue: no filter bar", async () => {
  const c = page(queue, "/queue?filter=all");
  await until(() => rows(c).length, "queue rows");
  assert(!c.querySelector(".toolbar, select"), "filter bar is still shown");
});

test("queue: model and official filters from a link narrow the list", async () => {
  const highLow = await modelHighOfficialLow();
  const c = page(queue, "/queue?filter=all&model=High&official=Low");
  await until(() => rows(c).length, "queue rows");
  assert(summaryText(c).startsWith(`${highLow} of 2263`), summaryText(c));
  for (const row of rows(c)) assert(row.textContent.includes("Model High") && row.textContent.includes("Low"), row.textContent);
});

test("queue: ID prefix from a link, empty result, and Clear filters", async () => {
  const c = page(queue, "/queue?filter=all&id=3127");
  await until(() => rows(c).length, "queue rows");
  assert(summaryText(c).startsWith("18 of"), summaryText(c));
  const d = page(queue, "/queue?filter=all&id=000000");
  await until(() => d.textContent.includes("No sites match these filters."), "empty message");
  [...d.querySelectorAll("button")].find((b) => b.textContent === "Clear filters").click();
  assert(summaryText(d).startsWith("2263 of"), summaryText(d));
  assert(!location.hash.includes("id="), location.hash);
});

test("queue: clicking a column header sorts, clicking again reverses", async () => {
  const c = page(queue, "/queue?filter=all");
  await until(() => rows(c).length, "queue rows");
  const header = () => [...c.querySelectorAll("th")].find((th) => th.textContent.startsWith("Remaining wells"));
  const { items } = await getExport();
  const counts = items.map((s) => s.remaining_wells).filter((n) => n !== null);
  const wellsCell = () => rows(c)[0].querySelector("td.num").textContent;

  header().querySelector("button").click();
  equal(header().getAttribute("aria-sort"), "ascending");
  // Unknown counts sort before every number; otherwise the smallest count is first.
  const expectedFirst = items.some((s) => s.remaining_wells === null) ? "Unknown" : String(Math.min(...counts));
  equal(wellsCell(), expectedFirst, "first row ascending");

  header().querySelector("button").click();
  equal(header().getAttribute("aria-sort"), "descending");
  equal(wellsCell(), String(Math.max(...counts)), "first row descending");
});

test("queue: filters in the URL apply on load (chart links land here)", async () => {
  const c = page(queue, "/queue?filter=all&official=none");
  await until(() => rows(c).length, "queue rows");
  assert(summaryText(c).startsWith("13 of 2263"), summaryText(c));
});

test("queue: clicking a row opens that site", async () => {
  const c = page(queue, "/queue");
  await until(() => rows(c).length, "queue rows");
  const firstId = rows(c)[0].querySelector("a").textContent;
  rows(c)[0].querySelector("td:nth-child(3)").click();
  equal(location.hash, `#/sites/${firstId}`);
});

// Site detail -----------------------------------------------------------------

test("site: Previous/Next follow the queue list the site was opened from", async () => {
  const q = page(queue, "/queue");
  await until(() => rows(q).length, "queue rows");
  const ids = rows(q).map((r) => r.querySelector("a").textContent);
  const ctx = browseContext(ids[1]);
  equal([ctx.previous, ctx.next, ctx.position, ctx.total], [ids[0], ids[2], 2, 13]);

  const c = page(site, `/sites/${ids[0]}`, [ids[0]]);
  await until(() => c.querySelector(".site-detail"), "site detail");
  const [prev, next] = c.querySelectorAll(".browse-buttons button");
  assert(prev.disabled && !next.disabled, "first site: Previous disabled");
  next.click();
  equal(location.hash, `#/sites/${ids[1]}`);
  assert(c.querySelector(".back-link").textContent.includes("Needs review"), "back link label");
});

test("site: Show on map links to the site on the map; no-pin sites say so", async () => {
  const c = page(site, "/sites/159818", ["159818"]);
  await until(() => c.querySelector(".site-detail"), "site detail");
  equal(c.querySelector(".inline-action").getAttribute("href"), "#/map?site=159818");
  const { items } = await getExport();
  const noPin = items.find((s) => !s.coordinates).location_id;
  const d = page(site, `/sites/${noPin}`, [noPin]);
  await until(() => d.querySelector(".site-detail"), "site detail");
  assert(!d.querySelector(".inline-action") && d.textContent.includes("No single map point"), "no-pin text");
});

test("site: a generic attributes list renders as extra Site record rows", async () => {
  const { attributeFacts } = site;
  const rendered = attributeFacts([
    { key: "basin", label: "Basin", value: "Piceance", source: "owp_2026" },
    { key: "total_wells", label: "Total wells", value: 1200 },
    { key: "site_status", label: "Site status", value: null },
    { key: "nested", label: "Nested", value: { a: 1 } },
    { label: "No key", value: "x" },
  ]).flat();
  const dl = document.createElement("dl");
  dl.append(...rendered);
  equal([...dl.querySelectorAll("dt")].map((dt) => dt.textContent), ["Basin", "Total wells", "Site status"]);
  const values = [...dl.querySelectorAll("dd")].map((dd) => dd.textContent);
  equal(values, ["Piceance · owp_2026", (1200).toLocaleString(), "Unknown"]);
  equal(attributeFacts(undefined), []);
});

// Search by ID, site name or well API -----------------------------------------

test("site: official score, inspection summary and Load more through the history", async () => {
  const ranked = page(site, "/sites/159818", ["159818"]);
  await until(() => ranked.querySelector(".official-card .score"), "official score");
  equal(ranked.querySelector(".official-card .score").textContent, " · score 53");

  const c = page(site, "/sites/312749", ["312749"]);
  await until(() => c.querySelectorAll(".inspection").length, "inspections");
  const text = c.querySelector("#inspections").nextElementSibling.textContent;
  assert(text.includes("Inspections"), text);
  assert(c.textContent.includes("model's inspection inputs use an earlier cutoff"), "cutoff note missing");
  equal(c.querySelectorAll(".inspection").length, 10);
  const first = c.querySelector(".inspection");
  assert(first.querySelector(".corrective .due")?.textContent.includes("due"), "due date not shown");
  assert(first.textContent.includes("Corrective action") && first.textContent.includes("Spill"), first.textContent);
  assert(first.querySelector(".well-statuses .tag")?.textContent.includes("05-081-05086"), "well status tag missing");
  assert(!c.textContent.toLowerCase().includes("still open"), "no open/closed badges");
  [...c.querySelectorAll(".more-row button")].find((b) => b.textContent.startsWith("Load")).click();
  await until(() => c.querySelectorAll(".inspection").length === 20, "second page");
  assert(!c.querySelector(".more-row button"), "Load more should disappear at the end");
  assert(summaryText(c).includes("20 of 20"), summaryText(c));
});

test("site: a site with no inspections says so", async () => {
  const { items } = await getExport();
  const quiet = [];
  for (const s of items.slice(0, 400)) {
    const p = await client.getPrediction(s.location_id);
    if (p.inspection_summary?.inspection_count === 0) { quiet.push(s.location_id); break; }
  }
  if (!quiet.length) return; // every sampled site has inspections
  const c = page(site, `/sites/${quiet[0]}`, [quiet[0]]);
  await until(() => c.querySelector("#inspections"), "inspection heading");
  assert(c.textContent.includes("no inspections on record"), "empty state missing");
});

// Sanitization ----------------------------------------------------------------

test("markup in source data shows as text on every page and in map labels", async () => {
  const payload = '<img src=x onerror="window.__injected=1"><b>bold</b>';
  const dataset = await loadColorado();
  const target = dataset.export.items.find((s) => s.location_id === "159818");
  Object.assign(target, { site_name: payload, county: payload });
  dataset.wells["159818"] = [{ api: "05-103-40674", well_name: payload, operator: payload, status: payload }];
  const hostile = createApiClient({ fetch: createMockFetch({ scenario: "colorado", loadColorado: async () => dataset }) });
  const render = async (view, hash, params, ready) => {
    history.replaceState(null, "", `${location.pathname}#${hash}`);
    const container = document.createElement("main");
    stage.replaceChildren(container);
    let cached;
    view.render({ client: hostile, getExport: () => (cached ??= hostile.exportSites()), params, query: new URLSearchParams(hash.split("?")[1] ?? ""), container });
    await until(() => ready(container), hash);
    return container;
  };
  const pages = [
    await render(site, "/sites/159818", ["159818"], (c) => c.querySelector(".site-detail")),
    await render(queue, "/queue?filter=all&id=159818", [], (c) => c.querySelector("tbody tr")),
    await render(site, "/sites?q=WRS", [], (c) => c.querySelector(".results").children.length),
  ];
  const label = markerLabel(target);
  for (const c of [...pages, label]) {
    assert(!c.querySelector("img, b"), `markup was parsed: ${c.innerHTML.slice(0, 120)}`);
  }
  assert(pages[0].textContent.includes(payload), "payload should appear as literal text");
  assert(label.textContent.includes(payload), "map label should show the payload as text");
  await new Promise((r) => setTimeout(r, 50));
  equal(window.__injected, undefined, "injected handler ran");
});

// Admin -----------------------------------------------------------------------

function adminPage(scenario = "baseline") {
  setOperatorSession(null);
  const adminClient = createApiClient({ fetch: createMockFetch({ scenario }), getToken: getOperatorToken, onUnauthorized: () => setOperatorSession(null) });
  let cached;
  const state = { refreshed: 0 };
  const getAdminExport = () => (cached ??= adminClient.exportSites());
  history.replaceState(null, "", `${location.pathname}#/admin`);
  const container = document.createElement("main");
  stage.replaceChildren(container);
  admin.render({ client: adminClient, getExport: getAdminExport, refreshData: () => { cached = null; state.refreshed += 1; }, mode: "mock", params: [], query: new URLSearchParams(), container });
  return { c: container, state };
}
async function signIn(c, password) {
  const form = c.querySelector("form.signin");
  form.elements.username.value = "demo";
  form.elements.password.value = password;
  form.requestSubmit();
}
function chooseFiles(form) {
  for (const [name, file] of [["owp_zip", "OWP_SHP.ZIP"], ["wells_zip", "WELLS_SHP.ZIP"]]) {
    const dt = new DataTransfer();
    dt.items.add(new File(["zip"], file, { type: "application/zip" }));
    form.elements[name].files = dt.files;
  }
  form.elements.gis_as_of.value = "2026-12-09";
}

test("admin: wrong password shows the API message; right password signs in", async () => {
  const { c } = adminPage();
  await signIn(c, "wrong");
  await until(() => c.querySelector(".state.error"), "sign-in error");
  assert(c.textContent.includes("Wrong username or password."), c.textContent);
  await signIn(c, "demo-password");
  await until(() => c.querySelector(".session-bar"), "signed-in bar");
  assert(c.querySelector(".session-bar").textContent.includes("Signed in as demo"), "username missing");
  await until(() => c.textContent.includes("illustrative") || c.textContent.includes("Active snapshot"), "active data");
  c.querySelector(".session-bar button").click();
  await until(() => c.querySelector("form.signin"), "signed out");
  setOperatorSession(null);
});

test("admin: upload runs through the steps, publishes, shows counts and reloads data", async () => {
  const { c, state } = adminPage();
  await signIn(c, "demo-password");
  await until(() => c.querySelector('input[name="owp_zip"]'), "upload form");
  assert(c.textContent.includes("Inspections are carried forward"), "carry-forward note missing");
  const form = c.querySelector('input[name="owp_zip"]').form;
  assert(!form.checkValidity(), "the form should refuse to submit without files");
  chooseFiles(form);
  form.requestSubmit();
  await until(() => c.querySelector(".job-steps .step.active, .job-steps .step.done"), "job steps", 8000);
  equal([...c.querySelectorAll(".job-steps .step")].map((s) => s.textContent.replace(/^[✓…✕]/, "").replace(" (in progress)", "")), ["Validating files", "Building features", "Scoring sites", "Publishing"]);
  await until(() => c.querySelector(".count-tiles"), "published counts", 15000);
  equal(c.querySelectorAll(".count-tile").length, 4);
  assert(c.querySelector('a[href="#/queue?filter=changed"]'), "link to changed sites missing");
  equal(state.refreshed, 1);
  setOperatorSession(null);
});

test("admin: an empty archive fails and says the active data is unchanged", async () => {
  const { c } = adminPage();
  await signIn(c, "demo-password");
  await until(() => c.querySelector('input[name="owp_zip"]'), "upload form");
  const form = c.querySelector('input[name="owp_zip"]').form;
  chooseFiles(form);
  const dt = new DataTransfer();
  dt.items.add(new File([], "OWP_SHP.ZIP"));
  form.elements.owp_zip.files = dt.files;
  form.requestSubmit();
  await until(() => c.querySelector(".job-panel .state.error"), "failed job", 15000);
  assert(c.querySelector(".job-panel").textContent.includes("The active data is unchanged."), "unchanged note missing");
  setOperatorSession(null);
});

test("admin: restore asks first and runs as a job", async () => {
  const { c } = adminPage();
  await signIn(c, "demo-password");
  await until(() => [...c.querySelectorAll("button")].find((b) => b.textContent === "Restore baseline"), "restore button");
  const original = window.confirm;
  let asked = 0;
  window.confirm = () => { asked += 1; return asked > 1; };
  try {
    const button = [...c.querySelectorAll("button")].find((b) => b.textContent === "Restore baseline");
    button.click();
    await new Promise((r) => setTimeout(r, 50));
    assert(!c.querySelector(".job-panel h2"), "restore started without confirmation");
    button.click();
    await until(() => c.querySelector(".job-panel")?.textContent.includes("Baseline restored"), "restore finished", 15000);
  } finally {
    window.confirm = original;
    setOperatorSession(null);
  }
});

test("search: Location ID, site name and well API (with or without dashes)", async () => {
  const { items } = await getExport();
  assert(hasNames(items), "Colorado data has names");
  const ids = (text) => searchSites(items, text).map((m) => m.site.location_id);
  equal(searchSites(items, "159818")[0].matched, "exact_id");
  equal(ids("wrs a 1")[0], "159818");
  equal(ids("05-103-40674"), ["159818"]);
  equal(ids("0510340674"), ["159818"]);
  equal(ids("103-40674"), ["159818"]);
  equal(searchSites(items, "05-081-05086")[0].api, "05-081-05086");
  assert(ids("ILES DOME").includes("312749"), "name contains");
  equal(searchSites(items, "  "), []);
  equal(hasNames([{ location_id: "1" }]), false);
});

test("site lookup: a unique name match opens the site; several list names", async () => {
  const c = page(site, "/sites?q=FRAZEE%20B-10");
  await until(() => location.hash === "#/sites/384593" || c.querySelector(".match-list"), "search result");
  if (location.hash !== "#/sites/384593") {
    const first = c.querySelector(".match-list li");
    assert(first.textContent.includes("384593") && first.textContent.includes("FRAZEE B-10"), first.textContent);
  }
  const d = page(site, "/sites?q=ILES%20DOME");
  await until(() => d.querySelector(".match-list"), "name matches");
  assert(d.querySelector(".match-list").textContent.includes("ILES DOME UNIT 25"), "names shown in results");
});

test("site lookup: filter bar works alone and with a search term", async () => {
  const highLow = await modelHighOfficialLow();
  const c = page(site, "/sites?model=High&official=Low");
  await until(() => c.querySelector(".match-list"), "filtered results");
  assert(c.querySelector(".summary").textContent.startsWith(`${highLow} matching`), c.querySelector(".summary").textContent);
  equal(c.querySelector('select[name="model"]').value, "High");
  for (const name of ["model", "official", "wells", "reason", "pin"]) assert(c.querySelector(`select[name="${name}"]`), `${name} select`);
  const d = page(site, "/sites?q=ILES&model=High");
  await until(() => d.querySelector(".match-list"), "search + filter");
  const items = [...d.querySelectorAll(".match-list li")];
  assert(items.length > 0 && items.every((li) => li.textContent.includes("Model High")), "only model High");
  const e = page(site, "/sites?pin=no&wells=Unknown");
  await until(() => e.querySelector(".state.empty, .match-list"), "empty filter result");
  assert(e.textContent.includes("No sites match these filters."), e.textContent.slice(0, 200));
});

test("site detail and queue show the site name and well APIs", async () => {
  const c = page(site, "/sites/159818", ["159818"]);
  await until(() => c.querySelector(".site-detail"), "site detail");
  const wells = [...c.querySelectorAll("h3")].find((h3) => h3.textContent.startsWith("Wells (1)"));
  assert(wells, "wells table heading");
  const detailText = c.textContent;
  for (const part of ["Rio Blanco, Colorado", "WRS A 1 (OWP)", "Plugged and abandoned (PA)", "Not recorded"]) {
    assert(detailText.includes(part), `detail missing "${part}"`);
  }
  assert(c.querySelector("h2").textContent.includes("WRS A 1"), c.querySelector("h2").textContent);
  assert(c.querySelector(".api-list").textContent.includes("05-103-40674"), "well API chip");
  const q = page(queue, "/queue");
  await until(() => rows(q).length, "queue rows");
  assert([...q.querySelectorAll("th")].some((th) => th.textContent.startsWith("Site name")), "site name column");
});

// Charts ----------------------------------------------------------------------

async function modelHighOfficialLow() {
  const { items } = await getExport();
  return items.filter((s) => s.predicted_category === "High" && s.official_category === "Low").length;
}

test("charts: every non-zero bar and table count links to its sites", async () => {
  const c = page(charts, "/charts");
  await until(() => c.querySelector(".chart"), "charts");
  const bar = [...c.querySelectorAll("a.bar-row")].find((a) => a.textContent.startsWith("2–5"));
  assert(bar, "the 2–5 remaining-wells bar is not a link");
  equal(bar.getAttribute("href"), sitesLink({ wells: "2–5" }));
  const highLow = String(await modelHighOfficialLow());
  const cell = [...c.querySelectorAll(".agreement td a")].find((a) => a.textContent === highLow);
  equal(cell.getAttribute("href"), "#/queue?filter=all&official=Low&model=High");
  assert(![...c.querySelectorAll("a.bar-row")].some((a) => a.textContent.includes(" 0 (")), "zero bars are not links");
});

// Map -------------------------------------------------------------------------

test("map: category checkboxes hide and show points and update the count", async () => {
  const c = page(map, "/map");
  await until(() => c.querySelector(".leaflet-container"), "map", 30000);
  const status = () => c.querySelector(".summary").textContent.replace(/,/g, "");
  assert(status().startsWith("2066 of 2066"), status());
  const high = [...c.querySelectorAll(".legend-item")].find((l) => l.textContent.startsWith("High"));
  const box = high.querySelector("input");
  box.checked = false;
  box.dispatchEvent(new Event("change", { bubbles: true }));
  const highCount = Number(high.textContent.match(/\((\d+)\)/)[1]);
  assert(status().startsWith(`${2066 - highCount} of 2066`), status());
  assert(location.hash.includes("hide=High"), location.hash);
});

test("map: basemap tiles send the origin as Referer, which OpenStreetMap requires", async () => {
  const c = page(map, "/map");
  const tile = await until(() => c.querySelector("img.leaflet-tile"), "basemap tile", 30000);
  equal(tile.referrerPolicy, "strict-origin");
});

test("map: Find opens a site's popup; unknown and no-pin IDs explain why", async () => {
  const c = page(map, "/map");
  await until(() => c.querySelector(".leaflet-container"), "map", 30000);
  await new Promise((r) => requestAnimationFrame(r));
  const form = c.querySelector(".map-find");
  const find = (value) => { form.elements.site.value = value; form.requestSubmit(); };
  find("159818");
  const card = await until(() => c.querySelector(".site-card"), "site card");
  await until(() => card.textContent.includes("Plugged and abandoned (PA)"), "well status loads");
  const text = card.textContent;
  for (const part of ["WRS A 1", "API 05-103-40674", "Location ID 159818", "40.082694, -108.827778", "Rio Blanco, Colorado", "Not recorded", "Plugged and abandoned (PA)", "Open details", "Directions"]) {
    assert(text.includes(part), `card missing "${part}"`);
  }
  equal(card.querySelector("a.button.primary").getAttribute("href"), "#/sites/159818");
  assert(card.querySelector('a[href^="https://www.google.com/maps/dir/"]').href.includes("40.082694,-108.827778"), "directions link");
  card.querySelector(".icon-button").click();
  assert(!c.querySelector(".site-card"), "card closes");
  find("9999999999");
  assert(form.textContent.includes("No open site 9999999999"), form.textContent);
  const { items } = await getExport();
  find(items.find((s) => !s.coordinates).location_id);
  assert(form.textContent.includes("has no single map point"), form.textContent);
});

test("map: county filter, model-vs-official colors, grouping and tiles", async () => {
  const { items } = await getExport();
  const weld = items.filter((s) => s.county === "Weld" && s.coordinates).length;
  const c = page(map, "/map?county=Weld&color=agree&cluster=1");
  await until(() => c.querySelector(".leaflet-container"), "map", 30000);
  await until(() => c.querySelector(".summary").textContent.includes("Weld County"), "county filter", 30000);
  const status = c.querySelector(".summary").textContent.replace(/,/g, "");
  assert(status.startsWith(`${weld} of ${weld} sites on the map in Weld County`), status);
  equal(c.querySelector('select[name="county"]').value, "Weld");
  equal(c.querySelector('select[name="color"]').value, "agree");
  const labels = [...c.querySelectorAll(".legend-item")].map((l) => l.textContent.replace(/ \([\d,]+\)$/, ""));
  equal(labels, ["Matches official", "Model lower (review)", "Model higher", "Not ranked / no prediction"]);
  assert(c.querySelector('input[name="cluster"]').checked, "grouping on");
  await until(() => c.querySelector(".cluster-donut"), "cluster donuts", 30000);
  const tiles = [...c.querySelectorAll(".map-tiles .tile")].map((t) => t.textContent);
  assert(tiles[0].replace(/,/g, "").startsWith(`${weld}sites shown`), tiles[0]);
  const select = c.querySelector('select[name="county"]');
  select.value = "";
  select.dispatchEvent(new Event("change", { bubbles: true }));
  assert(c.querySelector(".summary").textContent.replace(/,/g, "").startsWith("2066 of 2066"), "all counties again");
});

// Runner ----------------------------------------------------------------------

export async function run(output) {
  const results = [];
  for (const { name, fn } of tests) {
    try {
      await fn();
      results.push({ name, ok: true });
    } catch (error) {
      results.push({ name, ok: false, error: error.message });
    }
  }
  stage.replaceChildren();
  history.replaceState(null, "", location.pathname);
  const failed = results.filter((r) => !r.ok).length;
  output.innerHTML = results
    .map((r) => `<li class="${r.ok ? "pass" : "fail"}">${r.ok ? "✓" : "✗"} ${r.name}${r.ok ? "" : ` — ${r.error}`}</li>`)
    .join("");
  document.title = failed ? `FAIL ${failed}/${results.length}` : `PASS ${results.length}/${results.length}`;
  window.testResults = { passed: results.length - failed, failed, results };
}
