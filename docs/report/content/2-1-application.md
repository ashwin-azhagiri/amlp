### User Experience

The review app is plain JavaScript with no build step, served by
the API at the same address. Every page gets its data through one API client,
which talks either to the live API or to built-in demo data, so
the app can be shown without a server.

| Page | What a reviewer does there |
| --- | --- |
| Review queue | Works through the sites that need review: those with no official priority, new sites and changed sites. Sorted High, Medium, Low, with filters and paging |
| Site lookup | Finds a site by Location ID, site name or well API number |
| Site details | Compares the official priority category and score with the model's suggested category. Shows the wells, the inspection history with findings and corrective actions, and what changed |
| Map | Shows sites by category and county, with a search that opens a site's card |
| Charts | Shows counts by category, agreement between the model and the state, wells and review reasons. Every bar links to its sites |
| Admin | Operators sign in, upload new data, follow the job and restore the baseline snapshot |

: {tbl-colwidths="[18,82]"}

The header always shows which data is live, for example "Data as of
2026-11-08", so a reviewer knows what they are looking at.

#### Safeguards

- **Display-only fields stay out of the model.** The server refuses to start
  if a display field such as operator or well API number appears among the model features.
  Placeholder values like "UNKNOWN" show as "Not recorded".
- **Security.** Operator accounts are created only from the terminal.
  Passwords are stored as salted PBKDF2 hashes outside the repository, sign-in
  tokens expire after one hour, and five failed sign-ins in five minutes block
  the client. All page text is inserted as plain text, so data from an
  uploaded file cannot run as code in a reviewer's browser.
- **Accessibility.** The app meets WCAG 2.1 AA in light and dark mode:
  higher-contrast colors, focus moved to new content after sign-in or a
  finished job, and keyboard alternatives for the map.

#### Testing

| Suite | Covers | Result |
| --- | --- | --- |
| Python tests | Database layers, raw-data protection, training and reloading, inference, API contract, refresh and publishing | 139 passed |
| Client tests (browser) | API client and demo data | 37 passed |
| Page tests (browser) | Clicking through real pages, including the admin flow and hostile text | 27 passed |
| Accessibility scan (axe-core) | WCAG 2.1 A and AA on every page and admin state | 8 passed, light and dark mode |
| Live API check | A running server against the API contract | Passed |

: {tbl-colwidths="[24,54,22]"}
