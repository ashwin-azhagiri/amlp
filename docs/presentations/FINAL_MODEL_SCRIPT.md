# Model segment script

479 words, about 3:10 at a steady pace (150 words a minute). The same text is in each slide's speaker notes.

## Slide 1: Data Pipeline

About 62 seconds.

Hi, I'm Ashwin Azhagiri, and I'll be presenting the data curation and model training pipelines. Our data comes from Colorado's Energy and Carbon Management Commission: the orphan site list, the statewide well file, and inspection records. The pipeline is built in layers. First we load the raw files into a SQLite database exactly as they were published. Then we harmonize them, which means cleaning up IDs and dates and linking wells and inspections to their sites. From that we build the model tables, with one row per site and 22 inputs: things like how many wells a site has, how old and deep they are, how recently it was inspected, how far it is from the nearest town, and who owns the surface. The label is the state's Low, Medium or High category. Out of 2,250 ranked sites, we set aside 450 at the start as a test set and developed on the other 1,800.

## Slide 2: Experiments

About 64 seconds.

With only 1,800 sites, a single validation split is pretty noisy, so we compared everything with repeated cross-validation, using the same splits each time. On the method side, we compared gradient-boosted trees against a random forest, logistic regression, a support vector machine and a small neural network. Boosted trees came out ahead of all of them, by about one to eight points. That's typical for a small tabular dataset, and they handle missing values on their own, which matters because many of our records are incomplete. We also tried predicting the state's numeric score instead of the category, but that missed more High-priority sites. On the input side, we went from 19 to 22 inputs by adding distance to the nearest town and city, and surface ownership. We tested several other inputs too, like inspection findings and community data, but they didn't help, so we left them out. Our rule was that every input has to describe the site itself.

## Slide 3: Results

About 66 seconds.

Once the model was final, we scored the 450 held-out sites one time. Accuracy is 75.3 percent, up from 64.9 for our original baseline, and just over our 75 percent goal. What matters more for reviewers is the High-priority sites: the model finds 80 of the 101, compared to 61 before, and only one High site gets predicted as Low. One caveat: the model learns the state's past decisions, not physical risk, so it's meant to help reviewers, not replace them. We built the models with scikit-learn and used Claude Code as a coding assistant. On the architecture side, the project has three parts: the data build, the training pipeline, and the app. Training saves the model as a file, and the app's server loads that same file along with the database. So when an operator uploads new files from the state, the server rebuilds the same 22 inputs and re-scores every site with the same model. Sam will show that in the demo.
