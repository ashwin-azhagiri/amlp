// Third-level headings are unnumbered.
#show heading.where(level: 3): it => block(above: 1.1em, below: 0.65em, text(weight: "bold", size: 11pt, it.body))
