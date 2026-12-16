# Final report

The report is written as plain Markdown files in this folder and built into
one PDF with [Quarto](https://quarto.org).

The sections, who is writing each one and the course requirement each one
answers are in the [outline](OUTLINE.md).

## How it works

- **You write text.** Each section is its own `.md` file in `content/`.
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

The PDF is written to `docs/report/_output/content/report.pdf`.

For a live preview that rebuilds on every save:

```sh
uv run --locked --group report quarto preview docs/report
```

## Writing tips

- A figure: put the image in `content/figures/` and write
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
| `content/report.qmd` | Title, authors and the order of the sections |
| `content/*.md` | One Markdown file per section |
| `content/figures/` | Images used in the report |
| `_quarto.yml` | Page size, margins, font size and numbering |
| `OUTLINE.md` | The sections, their page budgets and owners |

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
