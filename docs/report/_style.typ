// Headings below the second level are unnumbered.
#show heading.where(level: 3): it => block(above: 1.1em, below: 0.65em, text(weight: "bold", size: 11pt, it.body))
#show heading.where(level: 4): it => block(above: 1em, below: 0.6em, text(weight: "regular", style: "italic", size: 11pt, it.body))
