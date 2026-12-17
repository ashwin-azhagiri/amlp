# Notes for AI assistants helping with the report

Read `README.md` in this folder first.

- The report is plain Markdown, one file per section in `content/`, built
  into a PDF with Quarto. Write report text into the section file as
  Markdown. Do not create Word, Google Docs, LaTeX or HTML versions of the
  report.
- `OUTLINE.md` shows which course requirement each section answers.
- Take facts and numbers from the repository (`docs/RESULTS.md`,
  `docs/MODEL_INPUTS.md`, `docs/DATA_LAYERS.md`, `API.md`). Do not invent
  figures or citations.
- Build from the repository root with
  `uv run --locked --group report quarto render docs/report/content` and check
  the page count in `docs/report/_output/report.pdf`. Part 1 is limited to 2
  pages and part 2 to 10 pages.
