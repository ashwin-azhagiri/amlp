### Data and Training Pipeline

The application database and the trained model that the application loads are produced
ahead of time by two steps, each in its own top-level folder
(@fig-architecture-pipeline).

![The data and training pipeline. Dashed boxes are files.](figures/architecture-pipeline.svg){#fig-architecture-pipeline width=100%}

**The database build pipeline** produces the application database, a single SQLite
file. It stores the source files unchanged, harmonizes them, and derives the
model-ready tables with one row per site. The Data section describes these three layers.

**Training** reads the model-ready tables, computes the model features,
trains and evaluates the classifier, and saves it as a single model file with
a description of its features.

The application and the training code compute model features with the same
functions, so a site scored by the server gets the same prediction as the
same site scored in training. A test checks this for all 2,263 open sites.
