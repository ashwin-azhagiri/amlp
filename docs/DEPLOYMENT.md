# Deployment options

The class demo needs a shareable URL that shows the model in action. Deploy
the UI, Python service, trained model, and full application SQLite database
at one public HTTPS origin. Budget for the roughly 4.6 GiB database and working
space on the backend host. Rebuild it from the tracked inputs using
[onboarding](../ONBOARDING.md#build-the-application-database). The historical
1.5 MiB inference extract supports the standalone prediction example.
See [the course requirements](course_requirements.md) and
[the baseline inference snapshot](../SUBMISSION.md#demo--technical-handoff).

The baseline database can be rebuilt on the host from the repository. Refresh and upload add a
worker and require durable storage for the active and previous release plus
job status. On a host with temporary local files, persist those artifacts
outside the web instance or run the import worker on a persistent machine.
Verify recovery after a restart before enabling operator uploads. See the
[refresh and upload contract](../API.md#refresh-and-upload-contract).

## Choose a host

| Option | When to use it | Cost and limits |
| --- | --- | --- |
| **Microsoft Dev Tunnels** | Share an app running on a laptop, desktop, or VM during a scheduled demo. | A persistent tunnel provides a reusable HTTPS URL. Keep both the app and tunnel process running. The web-forwarding request body cap is **16 MB**. [Tunnel FAQ](https://learn.microsoft.com/azure/developer/dev-tunnels/faq) · [Limits](https://learn.microsoft.com/azure/azure-resource-manager/management/azure-subscription-service-limits#dev-tunnels-limits) |
| **Render Free** | A small Python API and frontend at one URL. Deploy from GitHub. | Free service sleeps after 15 minutes idle and takes about a minute to wake. Files changed at runtime are temporary, so ship the SQLite file with the app and open it read-only. [Plan details](https://render.com/docs/free) |
| **Heroku Basic with student credit** | A Python app that should stay awake between visits. | The GitHub Student Developer Pack offers **$13/month for 24 months**, enough to cover a **$7/month Basic dyno**. Heroku requires a credit card for account verification. Track the credit end date and any usage beyond the monthly credit. [Student offer](https://www.heroku.com/students/) · [Dyno pricing](https://devcenter.heroku.com/articles/usage-and-billing) · [Account verification](https://devcenter.heroku.com/articles/account-verification) |
| **Streamlit Community Cloud** | Adapt the teammate's Streamlit explorer to call our Python model directly. | Free for public apps. Apps sleep after 12 hours without traffic. [Hosting](https://streamlit.io/cloud) · [Sleep policy](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app) |
| **Azure App Service with student credit** | Use an existing Azure student account to serve the Python app. | Eligible full-time students can verify with their school email for **$100 in credit to use within 12 months**, with no credit card required. [Student offer](https://azure.microsoft.com/en-us/free/students) · [Python quickstart](https://learn.microsoft.com/azure/app-service/quickstart-python) |
| **Railway Free** | Another option for a low-traffic Python demo. | **$1/month of usage** after the trial. Services sleep when idle and stop for the rest of the billing cycle if the credit runs out. [Free plan](https://docs.railway.com/pricing/free-plan) |
| **GitHub Pages** | A static explorer that shows precomputed predictions for existing sites. | Serve HTML and JSON at a public URL. Live Python inference needs a separate backend. [Pages documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site) |

Use the PC or persistent VM option below for the planned full-database demo.
Before choosing a managed host from this list, verify storage, memory, and build
limits against the full application database, along with current terms and
student eligibility.

## Classroom demo: tunnel and access

Use a **persistent Microsoft Dev Tunnel** on the app's single HTTP port for a
scheduled class demo. Reusing the same tunnel and port keeps the HTTPS URL
stable. The URL serves the app while the host machine is online and both
processes are running. By default, Microsoft deletes inactive tunnels after
30 days. A small VM with a persistent disk and a supervised app process is a
better fit if the professor needs access over several days. [Tunnel FAQ](https://learn.microsoft.com/azure/developer/dev-tunnels/faq)

Tunnel access and app permissions are separate. For a time-limited class window,
we can allow anonymous access at the tunnel and require app sign-in for the UI
and its data endpoints. The host needs a Microsoft, Entra, or GitHub account.
Use temporary **viewer** credentials for search, maps, and results. Keep a
separate **updater** account for imports and job controls. Enforce permissions
on the backend, distribute temporary credentials out of band, and disable them
when the test window ends. A first-time visitor may see a Microsoft interstitial
before the app login. [Tunnel security](https://learn.microsoft.com/azure/developer/dev-tunnels/security)
· [Time-limited access](https://learn.microsoft.com/azure/developer/dev-tunnels/cli-commands)

- **Demo tab.** Show the current snapshot and an updater-only sample download,
  upload, job progress, and **Reset demo** action. Label the tab as a classroom
  sandbox. Enable the sample and reset operations on the server only in demo mode.
- **Sample package.** Use a vetted small update that visibly changes at least
  one site's review reason and exercises validation and staging. Label any
  synthetic records. A partial sample must merge into its named baseline and
  must be distinguished from a full export. Keep the multipart request below
  the tunnel's 16 MB cap. The full inspection ZIP alone is larger, so use the
  server's configured refresh for full exports or a host that allows them.
  [Tunnel limits](https://learn.microsoft.com/azure/azure-resource-manager/management/azure-subscription-service-limits#dev-tunnels-limits)
- **Shared state and reset.** Everyone reads the same active SQLite serving
  snapshot on one persistent host. The updater stages and publishes one import
  at a time. Readers can use the current snapshot while processing runs. Reset
  switches the demo back to the saved baseline and refuses to run during an
  active import. Keep durable job state and the previous snapshot for recovery.
  A managed database becomes useful if we need several hosts or concurrent
  writes. [SQLite concurrency](https://sqlite.org/wal.html#concurrency)
- **Rehearsal.** From another device or a fresh browser, verify that a viewer
  can sign in and read, and that the server rejects viewer writes. Run a sample
  update while two viewers browse, confirm the changed queue after publication,
  then reset and verify that the baseline returns. Check that both the app and
  active snapshot survive an intended host restart before sharing the URL.

## Prepare and verify the demo

- The current prediction entry point is a CLI. Serve its classifier through
  the [v1 API](../API.md), using the locked Python environment and the matching
  model bundle, site catalog, and SQLite snapshot. If using the explorer,
  verify coverage by ECMC Location ID before displaying predictions. A static
  fallback can serve exported predictions if the course accepts that demo format.
- Run the existing prediction check against the full application database.

  ```bash
  uv run --locked python scripts/predict.py 159818 --database data/amlp.sqlite
  ```

- Once deployed, check the public URL in a fresh browser and sign in if the
  release requires it. Verify a ranked site, a site without an official rank,
  and an unknown ID. Review startup and request errors in the host logs.
  Open a sleeping app before the presentation.
- Keep the deployed code version, model and inference database together. If an
  update fails, redeploy the previous working set. The baseline artifacts supply
  the database and model for recovery. If the app later needs shared writes or
  live updates, choose persistent storage for the serving data at that point.
