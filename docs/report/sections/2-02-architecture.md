## Architecture

The project has three parts, each in its own top-level folder, connected by
two files (@fig-architecture).

![The three parts of the project and the two files that connect them.](figures/architecture.svg){#fig-architecture width=100%}

**Data build** (`data_build/`) reads the preserved source files and writes one
SQLite database. The database has three layers, described in the Data section:
raw, harmonized and ML tables.

**Training** (`training/`) reads the ML tables, computes the model inputs,
trains and evaluates the classifier, and saves it as a single model file with
a description of its inputs.

**The application** (`app/`) is a Python server and a browser interface. The
server loads the database and the saved model file, scores every open site,
and serves the results through a JSON API. The review interface reads only
that API.

Two properties follow from this layout. First, the application and the
training code compute model inputs with the same functions, so a site scored
by the server gets the same prediction as the same site scored in training.
A test checks this for all 2,263 open sites. Second, the model and the data
are versioned separately. When an operator uploads newer ECMC files, the
server rebuilds the same 22 inputs from them and scores the sites with the
same saved model, without retraining.
