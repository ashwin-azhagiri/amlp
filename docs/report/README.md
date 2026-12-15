# Final report

The report is written as plain Markdown files in this folder and built into
one PDF with [Quarto](https://quarto.org).

## How it works

- **You write text.** Each section is its own `.md` file in `sections/`.
  Open yours, replace the comment at the top with your paragraphs, commit and
  push. Headings, bold, lists and tables are ordinary Markdown.
- **One command makes the PDF.** Quarto reads `report.qmd`, which lists the
  section files in order, and produces the PDF with the title page, numbering
  and page layout. Nobody formats anything by hand.
- **GitHub shows your section as you wrote it,** so you can read and review
  each other's text there without building anything.

Why this and not a shared document: the report lives next to the code, each
person edits a separate file so nobody overwrites anyone else, Git keeps the
history, and everyone gets an identical PDF because the Quarto version is
pinned in `uv.lock`.

If you prefer to draft somewhere else, such as a chat assistant or a
document editor, that is fine. Ask for the result as plain Markdown and paste
it into your section file. If that is a hassle, send the text to Ashwin and
it will be added for you.

You do not need to build the PDF to contribute. Build it when you want to
check length or layout.

## Build

From the repository root:

```sh
uv run --locked --group report quarto render docs/report
```

The PDF is written to `docs/report/_output/report.pdf`.

For a live preview that rebuilds on every save:

```sh
uv run --locked --group report quarto preview docs/report
```

## Writing tips

- A figure: put the image in `figures/` and write
  `![Caption.](figures/name.png){#fig-name width=80%}`. Refer to it in the
  text as `@fig-name`.
- A table: write an ordinary Markdown table. For a numbered caption add a
  line below it such as `: Caption. {#tbl-name}` and refer to it as
  `@tbl-name`.
- Text inside `<!-- -->` is a note for writers and does not appear in the PDF.
- Section numbers are added automatically. Do not type them in headings.

## Layout

| Path | Contents |
| --- | --- |
| `report.qmd` | Title, authors and the order of the sections |
| `sections/` | One Markdown file per section |
| `figures/` | Images used in the report |
| `_quarto.yml` | Page size, margins, font size and numbering |

Each section file starts with a comment giving its page budget and what to
cover. Comments do not appear in the PDF.

## Page limits

| Part | Limit |
| --- | --- |
| 1 Problem Statement | 2 pages |
| 2 Project Description | 10 pages |
| 3 Team and Pledge | No limit |

GitHub's preview of a section is for reading and review. Page counts come
from the PDF.

## Sections

This outline is tentative. Add, merge, rename or reorder sections as the
writing needs. The starting structure follows the items the course
instructions require, and the "Required item" column shows which one each
section answers, so that every item stays covered if the outline changes.

A section that spans several files has its heading in `report.qmd`.

| Section | File | Required item | Budget (pages) | Owner |
| --- | --- | --- | ---: | --- |
| 1.1 Problem Definition | `1-1-problem.md` | Define the problem | 0.5 | |
| 1.2 Evidence and Motivation | `1-2-evidence.md` | Motivate it with evidence | 0.5 | |
| 1.3 Why AI Is the Right Tool | `1-3-why-ai.md` | Why AI is the right tool | 0.5 | |
| 1.4 Societal Impact | `1-4-societal-impact.md` | Societal impact | 0.5 | |
| 2.1 Solution Approach: overview | `2-1-overview.md` | Solution approach | 0.5 | |
| 2.1 Solution Approach: user experience | `2-1-application.md` | Solution approach | 1.25 | |
| 2.1 Solution Approach: data refresh | `2-1-data-refresh.md` | Solution approach | 0.75 | |
| 2.2 Architecture: application | `2-2-architecture-application.md` | Architecture diagram or flowchart | 0.6 | |
| 2.2 Architecture: data and training pipeline | `2-2-architecture-pipeline.md` | Architecture diagram or flowchart | 0.6 | Ashwin |
| 2.3 Model Details: data | `2-3-data.md` | AI/ML model details | 1 | Ashwin |
| 2.3 Model Details: classifier | `2-3-model.md` | AI/ML model details | 0.75 | Ashwin |
| 2.3 Model Details: experiments | `2-3-experiments.md` | AI/ML model details | 1.25 | Ashwin |
| 2.4 Results and Evaluation | `2-4-results.md` | Results and evaluation | 1.25 | Ashwin |
| 2.5 Challenges and Solutions | `2-5-challenges.md` | Challenges and solutions, including how AI tools helped | 1.25 | Everyone |
| 2.6 Expected Impact | `2-6-impact.md` | Expected impact | 0.5 | |
| 3.1 Team Members and Contributions | `3-1-team.md` | Team members and each member's contribution | | Everyone |
| 3.2 Pledge | `3-2-pledge.md` | Signed pledge | | Everyone |

The page budgets are a starting split of the limits above, not targets.
Add your name in the Owner column when you take a section. If you add or
rename a file, update `report.qmd` and this table.
