# Midterm video script — data and modeling segment

Present **slides 7–9** immediately after the original proposal slide6.
The first six slides are historical proposal context; our new slides explain
what changed. Later slides retain the proposal continuation for reference.

Approximately **288 words**: about 2.1–2.4 minutes at120–140words/minute.
Use a short pause on each result; rehearse once with a timer. No live demo is
necessary for this segment. The same script is embedded in speaker notes.

## Slide 7 — Data, cleaning and split

Since the proposal, we built a dataset of 2,250 ranked sites from the latest Colorado GIS snapshot. We predict staff priorities, not independent environmental risk. SQLite separates raw records, harmonized entities and ML tables. Our eight inputs summarize well counts, age, depths, class and inspection history. We normalized identifiers, deduplicated records and flagged invalid or missing values. Independent reconstruction found no mismatches. We held out 450 sites for testing. Within 1,800 development sites, three-fold validation trained on 1,200 and validated on 600. Preprocessing was fitted only on training data.

## Slide 8 — Models, loss and tuning

We trained two simple models. A random forest predicts Low, Medium or High, learning nonlinear relationships without manually bucketing age or depth. A scaled sigmoid predicts a numerical score between zero and 100. It has no hidden layers and uses our NumPy homework's gradient-descent approach. Its loss is mean squared error plus regularization, penalizing large score errors more heavily. We compared four forest depth-and-leaf settings and three regression penalties on the same validation folds. We selected the classifier using macro F1 and High recall, and the regressor using average absolute score error.

## Slide 9 — Results and next steps

On the held-out test set, the forest achieved 64.9 percent accuracy versus 43.8 percent for the majority baseline. Macro F1 was 0.645 and High recall was 60.4 percent. The score model's average error was 8.83 points versus 11.38 for the median baseline. A separate development-only experiment added status, geography and action-history summaries and reached 71.7 percent accuracy with boosted trees. That is not a new test score, and our 75 percent goal remains unmet. County population is prepared but not trained; next we plan exponential population-proximity features. Our local prediction prototype works; GUI integration is still ahead.

## Recording cues

- Show only slides7–9 for this segment; do not read every slide label.
- Say “development-only” clearly before the71.7% result.
- County population is prepared, not trained; exponential population is planned.
- Current GUI/API integration is pending; the working artifact is a local CLI.
