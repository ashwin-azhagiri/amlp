// Accessibility checks: load the real app (Colorado mock) in a frame, visit
// each page and state, and run axe-core's WCAG 2.1 A/AA rules on it.
// Open tests/a11y.html; run it again with the OS (or DevTools) in dark mode to
// check the dark theme's contrast.

const frame = document.getElementById("app");
const tests = [];
const test = (name, fn) => tests.push({ name, fn });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function until(check, message, timeout = 20000) {
  const start = performance.now();
  for (;;) {
    const value = check();
    if (value) return value;
    if (performance.now() - start > timeout) throw new Error(`Timed out: ${message}`);
    await sleep(50);
  }
}

const doc = () => frame.contentDocument;
const $ = (selector) => doc()?.querySelector(selector);

async function open(hash) {
  if (!frame.src) {
    frame.src = `../index.html?api=mock#${hash}`; // demo data, even when the server serves this page
    await new Promise((r) => frame.addEventListener("load", r, { once: true }));
  } else {
    frame.contentWindow.location.hash = hash;
  }
  await until(() => $("main") && !$("main .state.loading"), `page ${hash}`);
}

// Run axe in the frame on the whole document and fail on any violation.
async function check(label) {
  await sleep(300); // let transitions settle so colors are final
  const win = frame.contentWindow;
  if (!win.axe) {
    const script = doc().createElement("script");
    script.src = new URL("../vendor/axe-core/axe.min.js", location.href).href;
    const loaded = new Promise((r) => script.addEventListener("load", r, { once: true }));
    doc().head.append(script);
    await loaded;
  }
  const result = await win.axe.run(doc(), {
    runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
    // Leaflet's own map panes and tiles are third-party; the map's keyboard
    // alternative (Find, Site lookup) is checked by the page text instead.
    exclude: [[".leaflet-pane"], [".leaflet-control-attribution"]],
  });
  if (result.violations.length) {
    const lines = result.violations.map(
      (v) => `${v.id} (${v.impact}): ${v.help} — ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")}`,
    );
    throw new Error(`${label}: ${lines.join(" ;; ")}`);
  }
}

test("review queue", async () => {
  await open("/queue");
  await until(() => $("tbody tr"), "queue rows");
  await check("queue");
});

test("site lookup with filters", async () => {
  await open("/sites?official=none");
  await until(() => $(".match-list li"), "matches");
  await check("lookup");
});

test("site detail with inspection history", async () => {
  await open("/sites/312749");
  await until(() => $(".inspection"), "inspections");
  await check("site detail");
});

test("map, with its keyboard alternative described", async () => {
  await open("/map");
  await until(() => $(".map"), "map");
  const hint = $("#map-keyboard-hint");
  if (!hint || $(".map").getAttribute("aria-describedby") !== "map-keyboard-hint") throw new Error("map keyboard hint missing");
  await check("map");
});

test("charts", async () => {
  await open("/charts");
  await until(() => $(".chart"), "charts");
  await check("charts");
});

test("admin: sign-in form and its error", async () => {
  await open("/admin");
  await until(() => $("form.signin"), "sign-in form");
  await check("sign-in");
  const form = $("form.signin");
  form.elements.username.value = "demo";
  form.elements.password.value = "wrong";
  form.requestSubmit();
  await until(() => $("form.signin .state.error"), "sign-in error");
  if (doc().activeElement !== form.elements.password) throw new Error("focus should return to the password field");
  await check("sign-in error");
});

test("admin: signed in, focus moves to the session line", async () => {
  const form = $("form.signin");
  form.elements.username.value = "demo";
  form.elements.password.value = "demo-password";
  form.requestSubmit();
  await until(() => $(".session-bar"), "signed in");
  if (!doc().activeElement?.classList.contains("session-status")) throw new Error(`focus is on ${doc().activeElement?.outerHTML.slice(0, 80)}`);
  await until(() => $(".admin-card dl"), "active data");
  await check("signed in");
});

test("admin: finished job, focus moves to the result", async () => {
  const win = frame.contentWindow;
  const form = $('input[name="owp_zip"]').form;
  for (const name of ["owp_zip", "wells_zip"]) {
    const dt = new win.DataTransfer();
    dt.items.add(new win.File(["zip"], `${name}.zip`, { type: "application/zip" }));
    form.elements[name].files = dt.files;
  }
  form.elements.gis_as_of.value = "2026-12-09";
  form.requestSubmit();
  await until(() => $(".job-panel .count-tiles, .job-panel .state.error"), "job result", 30000);
  if (doc().activeElement !== $(".job-panel h2")) throw new Error("focus should move to the job result heading");
  await check("job result");
  $(".session-bar button").click();
  await until(() => $("form.signin"), "signed out");
  if (doc().activeElement !== $('input[name="username"]')) throw new Error("focus should move to the username field after sign-out");
});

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
  const failed = results.filter((r) => !r.ok).length;
  output.replaceChildren(
    ...results.map((r) => {
      const li = document.createElement("li");
      li.className = r.ok ? "pass" : "fail";
      li.textContent = `${r.ok ? "✓" : "✗"} ${r.name}${r.ok ? "" : ` — ${r.error}`}`;
      return li;
    }),
  );
  const scheme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  document.title = failed ? `FAIL ${failed}/${results.length} (${scheme})` : `PASS ${results.length}/${results.length} (${scheme})`;
  window.testResults = { passed: results.length - failed, failed, results };
  return window.testResults;
}
