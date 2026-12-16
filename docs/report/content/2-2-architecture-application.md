### Application

<!--
Budget: 0.6 page. Draft written from the server code; the owner should check it.
-->

The application is a Python server and a browser interface
(@fig-architecture-application).

![The application as deployed. Dashed boxes are files.](figures/architecture-application.svg){#fig-architecture-application width=100%}

When the server starts, it opens the SQLite database and the saved model
file, checks that the model file matches the inputs the database provides,
and scores every open site once. It then answers requests from the review
interface through a JSON API. The interface reads only that API.

An operator who signs in can upload a newer pair of ECMC files. The server
validates the files, compares them with the data it is serving, rebuilds the
22 model inputs for every open site, scores the sites with the same saved
model and publishes the result. The model is not retrained. The operator can
also restore the original data.
