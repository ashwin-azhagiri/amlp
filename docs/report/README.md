# Final report

The report is written as Markdown files in `content/` and built into one PDF
with [Quarto](https://quarto.org). The [outline](OUTLINE.md) lists the
sections, their files and the course requirement each one answers.

## Build

From the repository root:

```sh
uv run --locked --group report quarto render docs/report/content
```

The PDF is written to `docs/report/_output/report.pdf`, which is not stored in
Git. The Quarto version is pinned in `uv.lock`.

The pledge page places three signature images from `content/signatures/`:
`samuel.png`, `ashwin.png` and `janvi.png`. They are not stored in Git, and
the build fails without them.

For a live preview that rebuilds on every save:

```sh
uv run --locked --group report quarto preview docs/report/content
```

## Layout

| Path | Contents |
| --- | --- |
| `content/report.qmd` | Title, authors, abstract and the order of the sections |
| `content/*.md` | One Markdown file per section |
| `content/figures/` | The two architecture diagrams |
| `content/signatures/` | Signature images for the pledge, not stored in Git |
| `content/_quarto.yml` | Page size, margins, font size and numbering |
| `content/_style.typ` | Heading and table styling |
| `content/typst-template.typ` | The title block |

## Writing

- A figure: put the image in `content/figures/` and write
  `![Caption.](figures/name.svg){#fig-name width=80%}`. Refer to it in the
  text as `@fig-name`.
- A table: write an ordinary Markdown table. For a numbered caption add a
  line below it such as `: Caption. {#tbl-name}` and refer to it as
  `@tbl-name`. Tables are kept on one page.
- Section numbers are added automatically. Do not type them in headings.
- If you add or rename a section file, update `content/report.qmd` and the
  outline.

## Page limits

| Part | Limit |
| --- | --- |
| 1 Problem Statement | 2 pages |
| 2 Project Description | 10 pages |
| 3 Team and Pledge, references and appendices | No limit |

Page counts come from the PDF.
