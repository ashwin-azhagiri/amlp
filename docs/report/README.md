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
| 2 Project Description and 3 Results and Reflection, together | 10 pages |
| 4 Team and Pledge | No limit |

GitHub's preview of a section is for reading and review. Page counts come
from the PDF.

## Sections

Each row notes which item of the course instructions the section answers.
A section that spans several files has its heading in `report.qmd`.

| Section | File | Answers | Budget (pages) | Owner |
| --- | --- | --- | ---: | --- |
| 1.1 Orphan Sites in Colorado | `1-1-problem.md` | Problem definition and evidence | 1 | |
| 1.2 Why Machine Learning | `1-2-why-ai.md` | Why AI is the right tool | 0.5 | Ashwin |
| 1.3 Who Benefits | `1-3-who-benefits.md` | Societal impact | 0.5 | |
| 2.1 The Application: overview | `2-1-overview.md` | Solution approach | 0.5 | |
| 2.1 The Application: user experience | `2-1-application.md` | Solution approach | 1.25 | |
| 2.1 The Application: data refresh | `2-1-data-refresh.md` | Solution approach | 0.75 | |
| 2.2 Architecture | `2-2-architecture.md` | Architecture diagram | 0.75 | Ashwin |
| 2.3 The Model: data | `2-3-data.md` | Model details | 1 | Ashwin |
| 2.3 The Model: classifier | `2-3-model.md` | Model details | 0.75 | Ashwin |
| 2.3 The Model: experiments | `2-3-experiments.md` | Model details | 1.25 | Ashwin |
| 3.1 Evaluation | `3-1-evaluation.md` | Results and evaluation | 1.25 | Ashwin |
| 3.2 Challenges | `3-2-challenges.md` | Challenges and solutions, how AI tools helped | 1.25 | Everyone |
| 3.3 Impact | `3-3-impact.md` | Expected impact | 0.5 | |
| 4.1 Team and Contributions | `4-1-team.md` | Team members and contributions | | Everyone |
| 4.2 Pledge | `4-2-pledge.md` | Signed pledge | | Everyone |

Add your name in the Owner column when you take a section.
