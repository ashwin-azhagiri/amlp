## Why AI Is the Right Tool

- **There are real decisions to learn from.** Colorado has already ranked
  2,250 of its 2,263 open sites. That gives a supervised classifier a
  well-defined target, the official Low, Medium or High category, instead of
  an invented risk score.
- **The evidence is large, scattered and structured.** Well counts, ages and
  depths, inspection history and location are spread across millions of
  records. A model can combine them for every site in seconds, the same way
  each time.
- **The inventory keeps changing.** New sites are added and data is revised. A
  trained model can re-score the whole inventory whenever ECMC publishes new
  files, and can suggest a priority for the 13 sites that have none yet.
- **Hand-written rules fall short.** Colorado publishes the factors it scores
  but not their weights or formula, so the ranking cannot be rebuilt by
  writing rules down. The useful patterns are combinations of fields: in
  cross-validation a linear model reached 64.9% accuracy and gradient-boosted
  trees reached 73.3%.

The model is a decision aid. It gives reviewers a consistent first pass and
points them to the evidence, and ECMC staff still set the final priority.
