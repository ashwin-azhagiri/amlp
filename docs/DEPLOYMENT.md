# Hosting options

One Python process serves both the API and the review app, so a host needs to
run one command and expose one HTTP port:

```bash
uv run --locked python app/server/serve_api.py --static app/ui --host 0.0.0.0
```

The server listens on `$PORT` when it is set, and on 8080 otherwise.

## What the host needs

- **The application database.** About 4.6 GiB, plus working space. It is not
  in Git. Build it on the host with
  [the README commands](../README.md#build-the-database), or copy a built file.
- **The trained model** in `artifacts/model/`, which is in Git.
- **Durable storage for `data/serving/`** if operators upload new data.
  Published snapshots, uploads and job records are kept there. On a host whose
  local files are temporary, uploads are lost on restart and the server
  returns to the baseline snapshot.
- **Credentials files outside the repository.** `--operator-credentials`
  enables sign-in and uploads. `--viewer-credentials` makes reviewers sign in
  too. Set `AMLP_TOKEN_SECRET` to keep operator sign-ins valid across restarts.
- **Room for uploads.** The two GIS archives are sent in one request, up to
  `--max-upload-mb` (default 100). A proxy or tunnel in front of the server
  must allow a request of that size.

See the [refresh and upload contract](../API.md#refresh-and-upload-contract)
for what an upload does.

## Hosts

Check storage, memory and build limits against the 4.6 GiB database before
choosing a managed host, along with its current terms.

| Option | When to use it | Cost and limits |
| --- | --- | --- |
| **A PC or VM with Microsoft Dev Tunnels** | Share the app from a machine you control. A persistent tunnel gives a reusable HTTPS URL while the app and the tunnel process are running. | Inactive tunnels are deleted after 30 days. The web-forwarding request body cap is **16 MB**, which is below the default upload limit. [Tunnel FAQ](https://learn.microsoft.com/azure/developer/dev-tunnels/faq) · [Limits](https://learn.microsoft.com/azure/azure-resource-manager/management/azure-subscription-service-limits#dev-tunnels-limits) · [Security](https://learn.microsoft.com/azure/developer/dev-tunnels/security) |
| **Render Free** | A small Python service at one URL, deployed from GitHub. | Sleeps after 15 minutes idle and takes about a minute to wake. Files changed at runtime are temporary. [Plan details](https://render.com/docs/free) |
| **Heroku Basic with student credit** | A Python app that should stay awake between visits. | The GitHub Student Developer Pack offers **$13/month for 24 months**, enough to cover a **$7/month Basic dyno**. Heroku requires a credit card for account verification. [Student offer](https://www.heroku.com/students/) · [Dyno pricing](https://devcenter.heroku.com/articles/usage-and-billing) |
| **Azure App Service with student credit** | An existing Azure student account. | **$100 in credit to use within 12 months**, with no credit card required. [Student offer](https://azure.microsoft.com/en-us/free/students) · [Python quickstart](https://learn.microsoft.com/azure/app-service/quickstart-python) |
| **Railway Free** | A low-traffic Python service. | **$1/month of usage** after the trial. Services sleep when idle and stop for the rest of the billing cycle if the credit runs out. [Free plan](https://docs.railway.com/pricing/free-plan) |

## Check a deployment

```bash
uv run --locked python app/server/check_api.py https://your-host.example
```

Then, in a fresh browser, open a ranked site (`159818`), a site without an
official category (`312749`) and an unknown ID, and sign in if the server
requires it. If an update fails, redeploy the previous code, model and
database together.
