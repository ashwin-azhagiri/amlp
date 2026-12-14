# Final report

The report is written in Markdown and built into a PDF with
[Quarto](https://quarto.org). Quarto is pinned in `uv.lock`, so everyone gets
the same renderer.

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
| Problem Statement | 2 pages |
| Project Description | 10 pages |
| Team and Pledge | No limit |

GitHub's preview of a section is for reading and review. Page counts come
from the PDF.

## Sections

| File | Section | Budget (pages) | Owner |
| --- | --- | ---: | --- |
| `1-1-problem.md` | The Problem | 0.5 | Sam |
| `1-2-evidence.md` | Evidence | 0.5 | Sam |
| `1-3-why-ai.md` | Why AI Is the Right Tool | 0.5 | Ashwin |
| `1-4-societal-impact.md` | Societal Impact | 0.5 | Janvi |
| `2-01-solution-approach.md` | Solution Approach | 0.75 | Sam |
| `2-02-architecture.md` | Architecture | 1 | Ashwin, Sam |
| `2-03-data.md` | Data | 1.25 | Ashwin |
| `2-04-model.md` | Model | 1 | Ashwin |
| `2-05-experiments.md` | Experiments | 1.25 | Ashwin |
| `2-06-results.md` | Results and Evaluation | 1.25 | Ashwin |
| `2-07-application.md` | Application and User Experience | 1.25 | Janvi |
| `2-08-data-refresh.md` | Data Refresh | 0.75 | Sam |
| `2-09-challenges.md` | Challenges and Solutions | 1 | Everyone |
| `2-10-impact.md` | Expected Impact and Future Work | 0.5 | Janvi |
| `3-1-team.md` | Team Members and Contributions | | Everyone |
| `3-2-pledge.md` | Pledge | | Everyone |
