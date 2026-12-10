// Operator page (#/admin): sign in, upload a new ECMC GIS pair, follow the
// import job, and restore the November baseline. Viewers never need this page;
// every admin call needs an operator token from POST /api/v1/admin/login.

import { getOperatorSession, onOperatorSessionChange, setOperatorSession } from "../api/index.js";
import { h, mount } from "../ui/dom.js";
import { formatExpiry } from "../ui/format.js";
import { errorState, loadInto } from "../ui/states.js";

export const title = "Data administration";

const STEPS = [
  { stage: "validating", label: "Validating files" },
  { stage: "building_features", label: "Building features" },
  { stage: "scoring", label: "Scoring sites" },
  { stage: "publishing", label: "Publishing" },
];
const COUNT_LABELS = [
  ["added_sites", "New sites"],
  ["removed_sites", "Removed sites"],
  ["changed_sites", "Changed sites"],
  ["needs_review_sites", "Need review"],
];
const DATE = /^\d{4}-\d{2}-\d{2}$/;

export function render({ client, getExport, refreshData, mode, container }) {
  const body = h("div");
  container.append(
    h("header", { class: "page-header" }, h("h1", {}, title), h("p", { class: "muted" }, "Upload new ECMC data to re-score every site and publish a new snapshot.")),
    body,
  );

  // Polling stops when the operator leaves the page.
  const controller = new AbortController();
  addEventListener("hashchange", () => controller.abort(), { once: true });

  // focus: move keyboard focus after a sign-in or sign-out replaces the page,
  // so screen-reader and keyboard users are not left on a removed element.
  const draw = ({ focus = false } = {}) => {
    const session = getOperatorSession();
    mount(body, session ? signedInView(session) : signInForm());
    if (focus) (session ? body.querySelector(".session-status") : body.querySelector('input[name="username"]'))?.focus();
  };
  const unsubscribe = onOperatorSessionChange(() => (body.isConnected ? draw({ focus: true }) : unsubscribe()));
  controller.signal.addEventListener("abort", () => unsubscribe(), { once: true });
  draw();

  function signInForm() {
    const message = h("div", { "aria-live": "polite" });
    const submit = h("button", { type: "submit" }, "Sign in");
    const form = h(
      "form",
      {
        class: "card admin-card signin",
        async onSubmit(event) {
          event.preventDefault();
          submit.disabled = true;
          mount(message);
          try {
            setOperatorSession(await client.login(form.elements.username.value, form.elements.password.value));
          } catch (error) {
            form.elements.password.value = "";
            mount(message, errorState(error));
            submit.disabled = false;
            form.elements.password.focus();
          }
        },
      },
      h("h2", {}, "Operator sign-in"),
      h("label", { class: "field" }, h("span", {}, "Username"), h("input", { name: "username", autocomplete: "username", required: true })),
      h("label", { class: "field" }, h("span", {}, "Password"), h("input", { name: "password", type: "password", autocomplete: "current-password", required: true })),
      mode === "mock" ? h("p", { class: "hint" }, "Demo data: sign in as demo / demo-password.") : null,
      submit,
      message,
    );
    return form;
  }

  function signedInView(session) {
    const current = h("div");
    const job = h("section", { class: "job-panel", "aria-live": "polite" });
    let busy = false;
    const setBusy = (value) => {
      busy = value;
      for (const control of body.querySelectorAll(".admin-action")) control.disabled = value;
    };

    const showCurrent = () =>
      loadInto(current, async () => {
        const data = await getExport();
        return h(
          "dl",
          { class: "facts" },
          [["Active snapshot", h("code", {}, data.snapshot_id)], ["GIS data as of", data.gis_as_of ?? "Unknown"], ["Open sites", `${data.items.length}`],
            ["Compared with", data.previous_snapshot_id ? h("code", {}, data.previous_snapshot_id) : h("span", { class: "muted" }, "No earlier snapshot")],
            ["Model", h("code", {}, data.model_version)]].map(([label, value]) => [h("dt", {}, label), h("dd", {}, value)]),
        );
      }, { message: "Loading the active data…" });

    // Confirm the token is still good (it may have expired or been signed out elsewhere).
    client.getSession({ signal: controller.signal }).catch(() => {});

    async function runJob(start, kind, activeBefore) {
      if (busy) return;
      setBusy(true);
      mount(job, h("h2", {}, kind === "restore" ? "Restoring the November baseline" : "Importing new data"), stepList(null, "queued"));
      try {
        const accepted = await start();
        const final = await client.pollJob(accepted.job_id, {
          intervalMs: 1000,
          signal: controller.signal,
          onUpdate: (update) => job.isConnected && job.children[1]?.replaceWith(stepList(update.stage, update.status)),
        });
        mount(job, ...jobResult(final, kind, activeBefore));
        focusHeading(job);
        if (final.status === "succeeded") {
          refreshData();
          showCurrent();
        }
      } catch (error) {
        if (error?.name === "AbortError") return;
        mount(job, h("h2", {}, kind === "restore" ? "Restore not started" : "Upload not started"), errorState(error), error?.status === 0 || error?.status >= 500 ? h("p", { class: "muted" }, "The active data is unchanged unless the job page says otherwise.") : null);
        focusHeading(job);
      } finally {
        setBusy(false);
      }
    }

    const upload = uploadForm(async (files) => {
      const before = (await getExport().catch(() => null))?.snapshot_id ?? null;
      await runJob(() => client.uploadSources(files), "upload", before);
    });

    const restore = h(
      "section",
      { class: "card admin-card" },
      h("h2", {}, "Restore the November baseline"),
      h("p", { class: "muted" }, "Republishes the November 8, 2026 snapshot. Uploaded snapshots are kept; uploading the same files again republishes them."),
      h(
        "button",
        {
          type: "button",
          class: "secondary admin-action",
          onClick: async () => {
            if (!confirm("Restore the November 8, 2026 baseline? Reviewers will see the November data until a new upload is published.")) return;
            const before = (await getExport().catch(() => null))?.snapshot_id ?? null;
            runJob(() => client.restoreBaseline(), "restore", before);
          },
        },
        "Restore baseline",
      ),
    );

    showCurrent();
    return [
      h(
        "div",
        { class: "session-bar" },
        h("span", { class: "session-status", tabindex: "-1" }, "Signed in as ", h("strong", {}, session.username), h("span", { class: "muted" }, ` · expires ${formatExpiry(session.expires_at)}`)),
        h(
          "button",
          {
            type: "button",
            class: "secondary",
            onClick: async () => {
              try {
                await client.logout();
              } catch {
                // The token is dropped locally either way.
              }
              setOperatorSession(null);
            },
          },
          "Sign out",
        ),
      ),
      h("section", { class: "card admin-card" }, h("h2", {}, "Active data"), current),
      upload,
      job,
      restore,
    ];
  }
}

// Announce a finished job by moving focus to its heading.
function focusHeading(panel) {
  const heading = panel.querySelector("h2");
  if (!heading) return;
  heading.setAttribute("tabindex", "-1");
  heading.focus();
}

function uploadForm(onSubmit) {
  const message = h("div", { "aria-live": "polite" });
  const file = (name, label, hint) =>
    h("label", { class: "field" }, h("span", {}, label), h("input", { type: "file", name, accept: ".zip,application/zip", required: true }), h("span", { class: "hint" }, hint));
  const form = h(
    "form",
    {
      class: "card admin-card",
      async onSubmit(event) {
        event.preventDefault();
        const owpZip = form.elements.owp_zip.files[0];
        const wellsZip = form.elements.wells_zip.files[0];
        const gisAsOf = form.elements.gis_as_of.value;
        if (!owpZip || !wellsZip || !DATE.test(gisAsOf)) {
          mount(message, h("p", { class: "hint invalid" }, "Choose both archives and the date ECMC published them."));
          return;
        }
        mount(message);
        await onSubmit({ owpZip, wellsZip, gisAsOf });
      },
    },
    h("h2", {}, "Upload new GIS data"),
    h("p", { class: "muted" }, "Download both shapefile archives from the ECMC GIS data page on the same day, then upload them together."),
    file("owp_zip", "Orphaned well sites archive", "OWP_SHP.ZIP"),
    file("wells_zip", "Wells archive", "WELLS_SHP.ZIP"),
    h("label", { class: "field" }, h("span", {}, "GIS as-of date"), h("input", { type: "date", name: "gis_as_of", required: true, max: new Date().toISOString().slice(0, 10) })),
    h("p", { class: "note" }, "Inspections are carried forward from the last extract (cutoff November 8, 2026); this upload changes the GIS data only."),
    h("button", { type: "submit", class: "admin-action" }, "Upload and re-score"),
    message,
  );
  return form;
}

function stepList(stage, status) {
  const reached = STEPS.findIndex((step) => step.stage === stage);
  return h(
    "ol",
    { class: "job-steps" },
    STEPS.map((step, index) => {
      const state =
        status === "succeeded" || index < reached ? "done" : index === reached ? (status === "failed" ? "failed" : "active") : "waiting";
      const mark = { done: "✓", active: "…", failed: "✕", waiting: "" }[state];
      return h("li", { class: `step ${state}` }, h("span", { class: "step-mark", "aria-hidden": "true" }, mark), step.label, state === "active" ? h("span", { class: "visually-hidden" }, " (in progress)") : null);
    }),
  );
}

function jobResult(job, kind, activeBefore) {
  if (job.status === "failed") {
    return [
      h("h2", {}, kind === "restore" ? "Restore failed" : "Import failed"),
      stepList(job.stage, "failed"),
      h("div", { class: "state error", role: "alert" }, h("strong", {}, job.error?.message ?? "The job failed."), h("p", {}, "The active data is unchanged.")),
    ];
  }
  if (kind === "restore" || job.counts === null) {
    return [h("h2", {}, "Baseline restored"), h("p", {}, "The November baseline is active: snapshot ", h("code", {}, job.snapshot_id), ".")];
  }
  const counts = job.counts;
  const duplicate = job.snapshot_id === activeBefore && COUNT_LABELS.every(([key]) => counts[key] === 0);
  if (duplicate) {
    return [h("h2", {}, "Nothing new"), h("p", {}, "These files match the data already published (snapshot ", h("code", {}, job.snapshot_id), ").")];
  }
  return [
    h("h2", {}, "Published"),
    h("p", {}, "Reviewers now see snapshot ", h("code", {}, job.snapshot_id), "."),
    h("div", { class: "count-tiles" }, COUNT_LABELS.map(([key, label]) => h("div", { class: "count-tile" }, h("strong", {}, `${counts[key]}`), h("span", {}, label)))),
    h("p", {}, h("a", { href: "#/queue?filter=changed" }, "Review new and changed sites →")),
  ];
}
