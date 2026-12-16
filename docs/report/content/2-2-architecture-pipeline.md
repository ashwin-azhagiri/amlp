### Data and Training Pipeline

The database and the model file that the application loads are produced
ahead of time by two steps, each in its own top-level folder
(@fig-architecture-pipeline).

![The data and training pipeline. Dashed boxes are files.](figures/architecture-pipeline.svg){#fig-architecture-pipeline width=100%}

**Data build** (`data_build/`) reads the preserved source files and writes one
SQLite database. The database has three layers, described in the Data section:
raw, harmonized and ML tables.

**Training** (`training/`) reads the ML tables, computes the model inputs,
trains and evaluates the classifier, and saves it as a single model file with
a description of its inputs.

The application and the training code compute model inputs with the same
functions, so a site scored by the server gets the same prediction as the
same site scored in training. A test checks this for all 2,263 open sites.
