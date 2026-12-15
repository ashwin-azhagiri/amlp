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
| 1 Problem Statement | 2 pages |
| 2 Project Description | 10 pages |
| 3 Team Members and Contributions, 4 Pledge | No limit |

GitHub's preview of a section is for reading and review. Page counts come
from the PDF.

## Sections

The sections follow the list in the course instructions. A section that
spans several files has its heading in `report.qmd`.

| Section | File | Budget (pages) | Owner |
| --- | --- | ---: | --- |
| 1.1 Problem Definition | `1-1-problem.md` | 0.5 | |
| 1.2 Evidence and Motivation | `1-2-evidence.md` | 0.5 | |
| 1.3 Why AI Is the Right Tool | `1-3-why-ai.md` | 0.5 | |
| 1.4 Societal Impact | `1-4-societal-impact.md` | 0.5 | |
| 2.1 Solution Approach: overview | `2-1-overview.md` | 0.5 | |
| 2.1 Solution Approach: user experience | `2-1-application.md` | 1.25 | |
| 2.1 Solution Approach: data refresh | `2-1-data-refresh.md` | 0.75 | |
| 2.2 Architecture: application | `2-2-architecture-application.md` | 0.6 | |
| 2.2 Architecture: data and training pipeline | `2-2-architecture-pipeline.md` | 0.6 | Ashwin |
| 2.3 Model Details: data | `2-3-data.md` | 1 | Ashwin |
| 2.3 Model Details: classifier | `2-3-model.md` | 0.75 | Ashwin |
| 2.3 Model Details: experiments | `2-3-experiments.md` | 1.25 | Ashwin |
| 2.4 Results and Evaluation | `2-4-results.md` | 1.25 | Ashwin |
| 2.5 Challenges and Solutions | `2-5-challenges.md` | 1.25 | Everyone |
| 2.6 Expected Impact | `2-6-impact.md` | 0.5 | |
| 3 Team Members and Contributions | `3-team.md` | | Everyone |
| 4 Pledge | `4-pledge.md` | | Everyone |

Add your name in the Owner column when you take a section.
