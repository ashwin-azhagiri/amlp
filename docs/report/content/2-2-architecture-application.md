### Application

The system has a part that is built once from the baseline snapshot and a
part that runs live. An operator upload changes the published snapshot and
leaves the model as it is. @fig-architecture-application shows the live part. Appendix C
lists where each part is in the repository.

![The application as deployed. Dashed boxes are files.](figures/architecture-application.svg){#fig-architecture-application width=100%}

One Python server, written with the standard library only, serves
both the API and the review app at a single address. At startup it checks the
database, the model's checksum and a set of sample predictions, and refuses to
start if any display-only field is listed as a model feature. It reads the
application database read-only and serves results from the active published snapshot.

| Route | Who | Returns |
| --- | --- | --- |
| `GET /healthz` | Anyone | Ready or not, after the startup checks |
| `GET /api/v1/sites` | Viewers | One page of sites, with search and review filters |
| `GET /api/v1/sites/{id}/prediction` | Viewers | Official and predicted category, official score, evidence, inspection summary, wells, changes |
| `GET /api/v1/sites/{id}/inspections` | Viewers | Inspection history, newest first, 10 per page |
| `GET /api/v1/sites/export` | Viewers | Every site's summary, for the map and charts |
| `POST /api/v1/admin/login`, `logout`; `GET /admin/session` | Operators | Sign in and out, check the token |
| `POST /api/v1/admin/uploads`, `restore`; `GET /admin/jobs/{id}` | Operators | Start a refresh or restore job, follow its progress |

: {tbl-colwidths="[40,13,47]"}

The API's contract is written down in the repository, and automated tests check that live responses match its examples exactly.
