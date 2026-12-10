# Model segment script

About 3:15 at a steady pace. 393 words. The same text is in each slide's speaker notes.

## Slide 1: From raw records to one working pipeline

About 63 seconds.

I built the model and the training pipeline. Our data comes from Colorado's Energy and Carbon Management Commission: the orphan site file, the statewide well file, and inspection records. We load them into one SQLite database and build one row per site with 22 inputs: well counts, age, depth and status, elevation, inspection history, the basin, the distance to the nearest town and city, and surface ownership. The official score and category are targets, never inputs. The repository has three parts: the data build, the training pipeline, and the app, and the app reads only the database and the saved model. We held out 450 of the 2,250 ranked sites from the start. Every decision was made by cross-validation on the other 1,800, over 30 repeated splits, and the held-out sites were scored once, at the end.

## Slide 2: Three rounds: more information beat a new method

About 60 seconds.

We ran three rounds of improvement. Adding information helped: distance to the nearest town and surface ownership raised cross-validation accuracy from 72 to 73.3 percent. Changing the method did not. We compared seven approaches on identical splits, including the course's methods. A random forest was slightly worse, and a neural network, a support vector machine and logistic regression trailed boosted trees by three and a half to eight points, which matches the lecture advice to stay shallow with small tabular data. We also researched Colorado's published scoring factors. Inspection findings and community data added nothing. One input, years on the state's list, gained a point only because new sites are almost always ranked Low, so we removed it: an input must describe the site, not its history in the program.

## Slide 3: Results: the 75% goal is met on held-out sites

About 58 seconds.

On the 450 held-out sites, the final model reaches 75.3 percent accuracy, up from 64.9 percent for our baseline forest, which meets our 75 percent goal. More important for reviewers, it finds 80 of the 101 High-priority sites, up from 61, and only one High site is predicted Low. The goal is met narrowly: cross-validation gave 73.3 percent, and these held-out sites were also used for the earlier models. The model learns the state's past decisions, not physical risk, so it supports reviewers rather than replacing them. The same saved model powers the app: the API, the review UI, and the upload that re-scores every site, which you will see in the demo. We used scikit-learn for the models and Claude Code as a coding assistant.
