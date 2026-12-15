# Notes for AI coding assistants

## Final report

The team's final report is in `docs/report/`. Read `docs/report/README.md`
before helping with it.

- The report is plain Markdown, one file per section in
  `docs/report/sections/`, built into a PDF with Quarto. Write report text
  into the section file as Markdown. Do not create Word, Google Docs, LaTeX
  or HTML versions of the report.
- If the person you are helping has not used this setup before, begin by
  offering a short explanation of how it works and why the team chose it,
  based on "How it works" in `docs/report/README.md`.
- Each section file starts with a comment giving its page budget and what to
  cover. The section table in `docs/report/README.md` shows which course
  requirement each section answers and who has taken it.
- Take facts and numbers from the repository (`docs/RESULTS.md`,
  `docs/MODEL_INPUTS.md`, `docs/DATA_LAYERS.md`, `API.md`). Do not invent
  figures or citations.
- Build with `uv run --locked --group report quarto render docs/report` and
  check the page count in `docs/report/_output/report.pdf`.
