// Interaction tests: render real pages with the Colorado mock, then click,
// type and select the way a reviewer would. Open tests/ui.html.

import { createApiClient } from "../src/api/client.js";
import { createMockFetch } from "../src/api/mock.js";
import { applyFilters, readFilters, sitesLink } from "../src/ui/filters.js";
import { browseContext } from "../src/ui/browse.js";
import * as queue from "../src/views/queue.js";
import * as charts from "../src/views/charts.js";
import * as map from "../src/views/map.js";
import * as site from "../src/views/site.js";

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
function choose(select, value) {
  select.value = value;
  select.dispatchEvent(new Event("change", { bubbles: true }));
}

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

test("queue: model and official filters narrow the list and update the URL", async () => {
  const c = page(queue, "/queue?filter=all");
  await until(() => rows(c).length, "queue rows");
  choose(c.querySelector('select[name="model"]'), "High");
  choose(c.querySelector('select[name="official"]'), "Low");
  assert(summaryText(c).startsWith("38 of 2263"), summaryText(c));
  assert(location.hash.includes("model=High") && location.hash.includes("official=Low"), location.hash);
  for (const row of rows(c)) assert(row.textContent.includes("Model High") && row.textContent.includes("Low"), row.textContent);
});

test("queue: ID prefix search and empty result with Clear filters", async () => {
  const c = page(queue, "/queue?filter=all");
  await until(() => rows(c).length, "queue rows");
  const input = c.querySelector(".toolbar input[type=search]");
  input.value = "3127";
  input.dispatchEvent(new Event("input", { bubbles: true }));
  assert(summaryText(c).startsWith("18 of"), summaryText(c));
  input.value = "000000";
  input.dispatchEvent(new Event("input", { bubbles: true }));
  assert(c.textContent.includes("No sites match these filters."), "empty message");
  [...c.querySelectorAll("button")].find((b) => b.textContent === "Clear filters").click();
  assert(summaryText(c).startsWith("2263 of"), summaryText(c));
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
  equal(c.querySelector('select[name="official"]').value, "none");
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

// Charts ----------------------------------------------------------------------

test("charts: every non-zero bar and table count links to its sites", async () => {
  const c = page(charts, "/charts");
  await until(() => c.querySelector(".chart"), "charts");
  const bar = [...c.querySelectorAll("a.bar-row")].find((a) => a.textContent.startsWith("2–5"));
  assert(bar, "the 2–5 remaining-wells bar is not a link");
  equal(bar.getAttribute("href"), sitesLink({ wells: "2–5" }));
  const cell = [...c.querySelectorAll(".agreement td a")].find((a) => a.textContent === "38");
  equal(cell.getAttribute("href"), "#/queue?filter=all&official=Low&model=High");
  assert(![...c.querySelectorAll("a.bar-row")].some((a) => a.textContent.includes(" 0 (")), "zero bars are not links");
});

// Map -------------------------------------------------------------------------

test("map: category checkboxes hide and show points and update the count", async () => {
  const c = page(map, "/map");
  await until(() => c.querySelector(".leaflet-container"), "map", 30000);
  const status = () => c.querySelector(".summary").textContent;
  assert(status().startsWith("2066 of 2066"), status());
  const high = [...c.querySelectorAll(".legend-item")].find((l) => l.textContent.startsWith("High"));
  const box = high.querySelector("input");
  box.checked = false;
  box.dispatchEvent(new Event("change", { bubbles: true }));
  const highCount = Number(high.textContent.match(/\((\d+)\)/)[1]);
  assert(status().startsWith(`${2066 - highCount} of 2066`), status());
  assert(location.hash.includes("hide=High"), location.hash);
});

test("map: Find opens a site's popup; unknown and no-pin IDs explain why", async () => {
  const c = page(map, "/map");
  await until(() => c.querySelector(".leaflet-container"), "map", 30000);
  await new Promise((r) => requestAnimationFrame(r));
  const form = c.querySelector(".map-find");
  const find = (value) => { form.elements.site.value = value; form.requestSubmit(); };
  find("159818");
  await until(() => c.querySelector(".leaflet-popup"), "popup");
  assert(c.querySelector(".leaflet-popup").textContent.includes("Open details"), "popup link");
  find("9999999999");
  assert(form.textContent.includes("No open site 9999999999"), form.textContent);
  const { items } = await getExport();
  find(items.find((s) => !s.coordinates).location_id);
  assert(form.textContent.includes("has no single map point"), form.textContent);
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
