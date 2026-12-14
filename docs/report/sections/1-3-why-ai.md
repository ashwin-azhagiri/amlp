## Why AI Is the Right Tool

Colorado publishes the factors it scores when it ranks an orphan site, such as
well age, nearby population, spills and equipment condition. It does not
publish the weights or the formula, and several of the factors come from field
assessments that are not in the public data. The ranking therefore cannot be
reproduced by writing the rules down.

What is public is the outcome: 2,250 open sites that already carry an official
Low, Medium or High category, together with records describing each site's
wells and inspection history. That is a supervised learning problem. A model
can learn the relationship between a site's public record and the category the
state gave it, and then suggest a category for a site that has none yet.

The relationship is not simple enough for hand-written rules. No single field
separates the categories, many values are missing, and the inputs mix counts,
dates, distances and categories. In our experiments a linear model reached
64.9% accuracy in cross-validation and gradient-boosted trees reached 73.3%,
which shows that the useful patterns are combinations of fields that a learned
model finds and a simple rule does not.

The model does not decide anything. It gives reviewers a suggested category
and a place to start, for the sites the state has not ranked yet and for sites
whose records have changed.
