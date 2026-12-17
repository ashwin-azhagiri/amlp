## Challenges and Solutions

| Challenge | Solution |
| --- | --- |
| Site priorities, wells, inspections and tests come from separate files with different IDs and formats. | The database keeps the raw rows unchanged, then builds a harmonized layer with consistent Location IDs and 10-digit well API numbers, and from it the model-ready tables. When two source rows disagree about a site, no value is stored and the site is marked. |
| Colorado ranks sites, but most records describe single wells. | Wells are linked to sites through the GIS data and summarized into site-level features such as counts, ages, depths and how recent the inspections are. |
| The official score, operator names and records dated after the baseline snapshot could leak the answer into the model. | The score is not a model feature, and a startup check blocks display-only fields. Inspection features stop at the date of the baseline snapshot, and missing values are filled inside each training fold. |
| The baseline model reached 64.9% on the test set. | Adding well and site information and moving to boosted trees raised test accuracy to 72.7%. Distance to towns and surface ownership brought it to 75.3%. Other methods did not improve on boosted trees. |
| Years on the official list raised accuracy as a model feature, but pushed new sites toward Low. | We removed it and adopted a rule that a model feature must describe the site or its surroundings. |
| The state publishes new data regularly, and reviewers cannot be expected to run code to pick it up. | The admin refresh rebuilds all 22 features from uploaded GIS files, re-scores every site with the trained model and publishes the result in one step. It recognizes duplicate uploads and can restore the baseline snapshot. |
| Accepting uploads exposes the server to oversized archives and to text that could run as code in a reviewer's browser. | Archives are read in memory with a size cap and saved under fixed names, and all text is shown as plain text. |
| ECMC does not publish what its inspection result codes (S, U, V, Y, N and others) mean. | The app shows each raw code with an interpretation marked "unconfirmed". |
| Model, backend and frontend changed at the same time. | Work was split by role on separate branches and merged into main. An API contract with tests kept the frontend and backend in step. |

: {tbl-colwidths="[42,58]"}

### How AI Tools Helped

We used AI coding assistants throughout the project, and treated their output
like a teammate's draft: every change was read, run and tested before it was
merged. The project's ML framework is **scikit-learn**, and the AI tools helped us
build around it.

| Tool | Used by | How it helped |
| --- | --- | --- |
| **Claude Code** (in VS Code) | Samuel | Helped write and debug the API server and backend: site and well details, inspection history, operator sign-in, the admin refresh and snapshot publishing. Also used to run the test suites, pull and verify the team's latest main, and fix a test broken by a later change. |
| **Claude Code** and **OpenAI Codex** | Ashwin | Implementing the database build pipeline, the model features and the training code, following our design. Validating column formats, type conversions and joins in the data. Running the planned experiments and drafting documentation. |
| **Claude** (chat) | Samuel | Planning the build, writing documentation (build guide, README drafts, handoff notes) and preparing presentation materials. |
| **Claude** | Janvi | Writing and debugging the review app's frontend code: the pages, the map and charts, and the API client. |

: {tbl-colwidths="[22,12,66]"}

**Where AI tools helped most:**

- **Speed on well-understood code.** API routes, request validation, and test
  scaffolding were drafted quickly, leaving more time for data and model
  decisions.
- **Security and accessibility fixes.** The assistant helped implement the
  security and accessibility fixes, such as making map tooltips treat site
  names as plain text and raising color contrast to meet WCAG 2.1 AA.
- **Keeping the team in sync.** The assistant summarized branches, test
  results and changes in plain language, which made merges and handoffs
  easier.

**Where we stayed in control:** model design, the test set evaluation
protocol, the decision of which model to serve, and the rules against leakage
were team decisions. The AI tools did not train or select the model on their
own.
