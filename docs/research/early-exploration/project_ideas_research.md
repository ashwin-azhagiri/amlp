**Applied Machine Learning project directions — research checked September 30, 2026**

The best starting point is a useful application built around an obtainable, measurable ML task. My first shortlist is sound captions, road-damage triage, scientific evidence retrieval, accessible photo feedback, building-load forecasting, bike-station demand, and wildlife-photo triage. These offer different kinds of work without requiring a partner organization to supply private data. Education misconceptions are especially appealing if competition-data access works.

This report researches 16 directions. Dataset facts come from the linked publishers, repositories, and papers. Proposed models, applications, scope, and difficulty assessments are my recommendations; no model performance or training cost has been measured. Small-file checks are recorded in [dataset_access_checks.json](dataset_access_checks.json). A successful metadata request is weaker evidence than loading the actual training data, and neither proves the proposed application will generalize.

The team's subsequent oil-and-gas idea has a separate [orphaned-well feasibility assessment](../../orphaned_well_feasibility.md), covering measured outcomes, existing Colorado priority ranks, additional data, and a commitment gate. The [October 3 national follow-up](../../orphaned_well_national_followup.md) audits broader DOI cost/methane outcomes, a provisional inventory join, and national groundwater measurements.

**What the course actually rewards**

The [assignment](../../aai_project.pdf) requires a real problem with broader societal impact, AI/ML at the core, a functional deployable app, at least one ML framework/library, a public GitHub repository, documented use of AI development tools, written reports, and presentations. The project rubric is technical execution 30%, presentation/report 30%, problem definition/impact 20%, innovation 10%, and live demonstration 10%. It does not require inventing a new algorithm or training a large model from scratch. A narrow problem, working app, honest evaluation, and clear explanation deserve more attention than model size.

The [syllabus](../../AAI_Syllabus_Stevens_F26.pdf) covers classification/regression, trees/SVMs/ensembles, CNNs/ResNet, transfer learning/TinyML, reinforcement learning, generative models, and transformers/LLMs. A sensible sequence is an early classical baseline followed by one course-aligned extension. Plan to have data and a first measurable result before investing heavily in the interface.

Timing needs confirmation: the dated schedule says proposal October 2, progress presentation October 30, final presentation December 4, and report December 11. Elsewhere the syllabus says proposal Week 4 and finals Weeks 14/15, and its cover says Spring 2026 despite September–December dates. Use the current Canvas/instructor schedule for deadlines; do not infer dates from the filename alone. Team size is up to four. This research assumes a laptop, optional access to a GPU, and no required paid API or new data partnership.

**Comparison of directions**

Compute estimates describe a small initial experiment. Fine-tuning, repeated experiments, larger images, and deployment can increase the requirements.

| # | Direction | First useful app | First model | Data/access position | Assessment |
|---|---|---|---|---|---|
| 1 | Sound accessibility | Caption a short recording | MFCC features + SVM | Metadata and one WAV decoded; public archive | Shortlist; small and demonstrable |
| 2 | Road maintenance | Highlight defects for review | Pretrained detector | Publisher metadata/label map checked; country archive still needs loading | Shortlist; GPU useful |
| 3 | Scientific evidence | Retrieve and highlight claim evidence | TF-IDF retrieval + classifier | Full small data archive parsed | Shortlist; CPU baseline |
| 4 | Photo accessibility | Flag photo quality problems | Image statistics + classifier | Annotations reachable; image download and annotation terms need checking | Shortlist with access gate |
| 5 | Campus energy | Forecast load and inspect deviations | Seasonal baseline + tree ensemble | Actual CSV headers and metadata checked | Shortlist; CPU baseline |
| 6 | Bike-share planning | Map expected station trips | Historical mean + Poisson regression | Monthly archive listing verified | Shortlist; CPU baseline |
| 7 | Conservation | Sort empty/animal images | Frozen CNN features + classifier | Benchmark annotations parsed; individual image HEAD checks pass | Shortlist; GPU useful |
| 8 | Math education | Rank likely misconceptions | TF-IDF + linear classifier | Kaggle download not authenticated/verified | Conditional; promising educational use |
| 9 | Civic services | Forecast workload or closure probability | Logistic regression/tree ensemble | Official API metadata inspected | Viable; label semantics matter |
| 10 | Air quality | Replay daily forecasts | Persistence + lagged regression | Public bulk files documented | Viable; live inputs are a separate problem |
| 11 | Plant health | Measure field generalization | Frozen/fine-tuned ResNet | Publisher datasets available; loader/taxonomy need testing | Viable research question |
| 12 | Litter cleanups | Detect litter in scenes | Pretrained detector | Annotation source documented; image URLs/rights need audit | Conditional; appealing demo |
| 13 | Energy control/RL | Compare storage controllers | Rule-based controller → RL | Schema and one annual building CSV parsed | Stretch; simulator, not field deployment |
| 14 | Disaster response | Route messages into review queues | TF-IDF + SVM | Text subset advertised; access and restrictive terms need review | Conditional |
| 15 | Restaurant operations | Explain next-inspection risk | Prior-score baseline + regression | Official dataset/API inspected | Conditional on usable histories |
| 16 | SMS screening | Explain spam probability | Character n-grams + classifier | Small public download reachable | Fallback; needs a distinctive experiment |

**1. Sound captions for accessibility**

Build an app where a deaf or hard-of-hearing user uploads a short recording and receives a sound category, confidence, and an uncertain result when appropriate. The initial workflow is describing recordings; continuous emergency alerting would require much more representative data and evaluation.

Data: [ESC-50](https://github.com/karolpiczak/ESC-50) contains 2,000 five-second recordings across 50 balanced classes, with predefined folds that group common source recordings. The full collection is roughly 600 MB. Its license is CC BY-NC 3.0; the ESC-10 subset is CC BY. I fetched the metadata, confirmed 400 examples per fold and 40 per class, and decoded one mono 44.1 kHz WAV. The publisher also warns about class-dependent preprocessing/bandlimiting.

Compare an MFCC-summary/SVM baseline with a small log-mel CNN. Optional extension: quantize a compact model and measure accuracy, model size, and inference latency. Start with a modest set of useful sounds and distractors rather than all 50 classes. Relevant examples include knocking, alarms, and dogs.

Evaluate macro-F1, per-class recall, confidence calibration, and rejection coverage using the official folds. Separately test overlapping sounds and recordings made on another device/in another room. A collection of isolated sounds does not establish performance in noisy homes, and distractor classes do not automatically represent every unknown sound.

First data gate: decode the chosen classes, run the feature baseline, and collect a small independent robustness set of recordings you own. This is one of the easiest directions to turn into a visible demo and a TinyML experiment.

**2. Road-damage triage for maintenance crews**

A road inspector uploads photographs; the app marks candidate cracks/potholes and lets a person accept, reject, or prioritize them. The useful research question is whether a detector trained in one country works on another road/camera setting.

Data: [RDD2022's publisher record](https://figshare.com/articles/dataset/RDD2022_-_The_multi-national_Road_Damage_Dataset_released_through_CRDDC_2022/21431547) lists 47,420 images across six countries and more than 55,000 damage instances, under CC BY 4.0. The [official repository](https://github.com/sekilab/RoadDamageDetector) supplies country downloads, including Czech data around 245 MB and US data around 424 MB. The full archive is about 13.26 GB in decimal units. I retrieved publisher metadata, the directory listing, and the four-class label map. Training folders contain XML boxes; official test labels are withheld. Country archives and image/box alignment remain untested.

Use an image-level damage-presence classifier as a simpler baseline, then fine-tune a detector such as Faster R-CNN with a ResNet backbone. A GPU makes the detection phase more practical. Avoid starting with severity prediction: appearance labels do not establish engineering urgency.

Hold out labeled training images for local evaluation and reserve another country for generalization. Group routes/sequences if metadata permits and audit near duplicates. Report mAP, damage recall, false positives on clean images, and latency.

First data gate: obtain one country, overlay boxes on 50 images, count each class, and verify a brief fine-tuning run. This is my strongest option for a visual public-service demo.

**3. Scientific claim evidence finder**

A reader enters a claim; the app retrieves relevant abstracts, highlights evidence sentences, and shows support, contradiction, or insufficient evidence within the available corpus. The core contribution can be a transparent retrieval-and-classification pipeline; generated prose is optional.

Data: [SciFact's official repository](https://github.com/allenai/scifact) and [paper](https://arxiv.org/abs/2004.14974) provide scientific claims, abstracts, rationale sentences, and evidence labels. I downloaded and parsed the official 3.12 MB archive: 809 training claims, 300 development claims, 300 unlabeled test claims, and 5,183 abstracts. [Licenses](https://raw.githubusercontent.com/allenai/scifact/master/LICENSE.md) distinguish claims/annotations (CC BY 4.0), abstracts (ODC-By 1.0), and code (Apache 2.0). No account was needed.

Start with TF-IDF retrieval and a lexical/linear stance baseline. Compare frozen local sentence embeddings or a compact scientific-language encoder; fine-tuning is an extension, not a prerequisite. Do not feed `cited_doc_ids` or gold evidence into a system claiming to retrieve evidence from a new claim.

Measure retrieval recall@k, rationale F1, label macro-F1, and end-to-end evidence-plus-label performance. Report classification with gold evidence separately from the actual retrieval pipeline. Keep the official development set untouched for final testing or use the supplied cross-validation splits with a separate final holdout.

The corpus is small and claims are constructed for the benchmark. Missing evidence is not proof a claim is false, and an abstract-level result does not establish scientific consensus. First data gate: build retrieval, inspect a modest sample of failures, and verify that the evaluation rewards finding the right evidence. This is the strongest low-friction NLP direction.

**4. Photo quality feedback for blind photographers**

A user takes a photo; the app flags blur, poor exposure, framing problems, or obstruction, using accessible feedback. Start with unrecognizability and two common quality flaws rather than a complete visual-question-answering assistant.

Data: the [VizWiz quality dataset](https://vizwiz.org/tasks-and-datasets/image-quality-issues/) describes 39,181 images, five crowd judgments per image, and train/validation/test splits of 23,431/7,750/8,000. Its six named flaws are blur, overexposure, underexposure, improper framing, obstructions, and rotated views. The annotation CSV responded to HEAD with 200 and approximately 14.5 MB; image archives were not loaded. The [VQA](https://vizwiz.org/tasks-and-datasets/vqa/) and [captioning](https://vizwiz.org/tasks-and-datasets/image-captioning/) pages link the same image archive and state CC BY 4.0. The separately hosted quality CSV's exact license is less explicit; check the [quality repository](https://github.com/chiutaiyin/VizWiz-QualityIssues) before packaging annotations. Use released, redacted images.

Compare sharpness/exposure statistics with frozen CNN features and, if feasible, fine-tuning. Preserve the official splits, check duplicates, and report average precision, per-flaw recall, calibration, and the rate of falsely calling an unrecognizable image usable. Crowd agreement also provides a useful uncertainty analysis.

Detecting a framing flaw does not establish which direction to move the camera, and a quality label does not prove that a suggested retake improves the next photo. First data gate: confirm annotation-use terms, load a small image sample, match filenames, inspect label balance, and compare simple statistics against CNN features. This has a strong accessibility story and manageable modeling scope.

**5. Campus building-load forecasting**

A facilities dashboard forecasts tomorrow's hourly electricity use and lets an operator inspect large deviations from expected consumption. A historical replay is sufficient for an honest demo; a live campus connection can be a later development.

Data: [Building Data Genome 2](https://github.com/buds-lab/building-data-genome-project-2) supplies measured 2016–2017 hourly data for 3,053 meters in 1,636 buildings, with metadata and weather. Its [license](https://raw.githubusercontent.com/buds-lab/building-data-genome-project-2/master/LICENSE) is CC BY-SA 4.0. All CSVs use [Git LFS](https://github.com/buds-lab/building-data-genome-project-2/wiki/Git-LFS); ordinary raw GitHub links return pointers. I fetched actual metadata and byte ranges from the media endpoint. The electricity file is roughly 175 MB and has timestamp plus 1,578 series; selecting 20–50 series reduces modeling/memory, but usually still requires transferring the wide CSV. [Actual raw electricity file](https://media.githubusercontent.com/media/buds-lab/building-data-genome-project-2/master/data/meters/raw/electricity.csv).

Compare same-hour-last-week predictions with linear regression and tree ensembles using calendar and past readings. For a true forecast, exclude realized future weather. Evaluate successive future months, per-building normalized MAE, peak-hour errors, and optionally performance on unseen buildings.

Start from raw readings and apply causal preprocessing after splitting. Publisher [cleaning documentation](https://github.com/buds-lab/building-data-genome-project-2/wiki/Meters-data-features) and [notebooks](https://github.com/buds-lab/building-data-genome-project-2/blob/master/notebooks/05_Anomaly-detection.ipynb) describe retrospective screening; distributed cleaned data should not be assumed safe for forecasting without inspection. Evaluate observed targets, not imputed ground truth.

There are no verified waste/fault labels: unexplained consumption is a deviation, not proven inefficiency or savings. First data gate: audit missingness, units, zeros, and resets in 20 meters, then beat a seasonal baseline on a future-month replay. This is my strongest straightforward tabular sustainability option.

**6. Bike-share station demand planner**

Build a map showing expected hourly departures/arrivals at stations and where predictions are uncertain. This could support transport planning; rider-facing use needs a clear distinction between expected trip activity and actual bike availability.

Data: [Citi Bike system data](https://citibikenyc.com/system-data) provides monthly trip histories and a separate live GBFS feed. The public archive listing was retrieved without an account and includes Jersey City files; August 2026's compressed file is about 4 MB. No individual trip records were fetched. The [data-use policy](https://citibikenyc.com/data-sharing-policy) permits analysis/product use but restricts redistributing the source data as a standalone dataset. Keep raw downloads out of the public repository.

Forecast observed station-hour starts or ends using calendar, station information, and counts available before issuance. Begin with historical station × weekday × hour averages and Poisson regression; add tree ensembles and causal lag features. Include zero-trip hours. Use chronological rolling evaluation with MAE/count deviance and breakdowns by station and peak period.

Observed rides represent served demand, not unmet demand. Trip histories do not reconstruct inventory, and published monthly files do not supply yesterday's activity for a live lag-based forecast. A historical replay works immediately; a current product needs an explicit update strategy. Showing live GBFS alongside the forecast does not create historical inventory labels.

First data gate: inspect one Jersey City month, audit station IDs/missingness and station changes, construct a complete hourly panel, then expand to multiple months for seasonality. This is the strongest local NY/NJ direction and a good CPU-first project.

**7. Wildlife camera-trap review assistant**

Let a conservation researcher upload a batch; separate empty frames from likely animals and offer candidate species for review. The important experiment is performance on unfamiliar cameras, where background memorization is exposed.

Data: [Caltech Camera Traps on LILA](https://lila.science/datasets/caltech-camera-traps) provides 243,100 images from 140 locations, 21 animal categories plus empty, under the CDLA permissive license. The publisher offers individual cloud objects, a resized CCT20 image archive around 6 GB, and benchmark annotations around 3 MB. I parsed the latter: 13,553 training images and separate familiar/unfamiliar-camera validation/test manifests, with 16 benchmark categories. Two individual image URLs returned HEAD 200. Images were not decoded; the full 105 GB collection is unnecessary.

Start with binary empty/animal detection or 4–6 frequent species using frozen ResNet features and a linear classifier; compare fine-tuning or a compact backbone. A small, metadata-selected subset is feasible. Keep bursts together and preserve camera-location separation. Report animal recall, false-empty rate, macro-F1, per-camera errors, and estimated human review reduction at a stated recall.

Use natural class prevalence in the test set even if training is rebalanced. Day/night shift and regional species coverage matter. Pre-cropping with another detector changes the pipeline and should be compared with a whole-image baseline.

First data gate: decode 100 individual images, verify camera/sequence fields, and count viable classes across held-out locations. This offers one of the clearest generalization studies and a useful batch-processing application.

**8. Math misconception assistant for teachers**

A teacher supplies a question, answer, and student explanation; the app ranks likely misconceptions and leaves the final interpretation to the teacher. The useful question is whether reasoning text improves predictions beyond knowing which question/answer was selected.

Data: [Eedi's publisher catalog](https://www.eedi.com/data-and-competitions) points to [MAP: Charting Student Math Misunderstandings](https://www.kaggle.com/competitions/map-charting-student-math-misunderstandings/overview). Targets combine category and misconception labels; the task uses top-three predictions. The published [competition rules](https://www.kaggle.com/competitions/map-charting-student-math-misunderstandings/rules) describe CC BY-NC 4.0 with academic/research use and redistribution restrictions tied to accepting the rules. Confirm the exact accepted terms through Kaggle before using or packaging the data. Login/rules acceptance is expected; authenticated data access and exact row counts were not verified.

Compare question/answer-only and explanation-inclusive TF-IDF classifiers, then frozen embeddings or a compact transformer. Use MAP@3/top-k recall, per-misconception errors, and confidence-based review. A split by question is required to support claims about new questions, though it may leave some labels without training coverage; measure that coverage explicitly.

The labels describe potential misconceptions, not a diagnosis of a student's understanding. The public misconception graph alone is not labeled student reasoning. Use synthetic explanations or consenting examples in the demo rather than publishing source student text.

First data gate: establish access, inspect schema/class counts, and determine whether an honest held-out-question experiment is possible. This is a strong education direction, but choose it only after the access check.

**9. Civic service workload or closure estimator**

Two related apps are possible: an agency workload forecast, or a resident-facing estimate of the chance a request will be administratively closed within seven days. Workload forecasting avoids making promises about service fulfillment.

Data: [NYC311 2020–present](https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2020-to-Present/erm2-nwe9) is updated daily. NYC's [official update notice](https://www.nyc.gov/opendata/news/all-news/311-Service-Requests-Updates) documents its split from 2010–2019 data and changed display labels; API fields such as `complaint_type` remain. Official metadata responded without credentials. Small [Socrata queries](https://dev.socrata.com/docs/app-tokens.html) can be unauthenticated, with an optional token for higher limits; do not query the full table unnecessarily. No explicit dataset-license field was found, so verify NYC reuse terms before distributing records.

For closure classification, use creation-time fields and label only requests with a complete seven-day observation window. Exclude current status, resolution text, closed date, and post-submission updates from predictors. Historical workload must be computed as of issuance, not using today's status.

Compare empirical category rates and logistic regression with a tree ensemble. Split chronologically with label-maturity gaps; report Brier score/calibration and subgroup errors. For volume prediction, compare weekly seasonal counts with count regression.

NYC's [reporting FAQ](https://www.nyc.gov/site/311reporting/faq/faq.page) says closure time is not fulfillment time. Routing fields may also have changed after submission. First data gate: restrict to one agency/problem family, audit label timing and field stability, and test a calibrated baseline. The civic impact is strong, but the interface must reflect what the labels mean.

**10. Air-quality forecast replay**

Build an interactive NY/NJ daily forecast replay, with uncertainty and an error view during smoke/ozone events. This makes a concrete environmental/public-health application without claiming immediate live monitoring.

Data: EPA's [AirData bulk files](https://aqs.epa.gov/aqsweb/airdata/download_files.html) include daily county AQI, monitor concentrations, and site information. The listed national 2025 county AQI file is about 1.56 MB compressed with 323,653 records; filter to a coherent NY/NJ geography and collect several years. Bulk downloads avoid the query API's registration step. EPA identifies AQS monitoring data as [public domain](https://www.epa.gov/outdoor-air-quality-data/do-i-need-request-permission-use-monitoring-data-and-graphics-airdata). File contents were not parsed in this research.

Compare persistence and seasonal baselines with lagged regression/tree ensembles. Evaluate chronological years/seasons, MAE, and precision/recall for elevated-AQI days. Treat 2023 as a separate stress test if enough relevant events are present. Do not treat multiple monitor rows as independent county outcomes.

EPA's [AQS API documentation](https://aqs.epa.gov/aqsweb/documents/data_api.html) explains that observations are not real-time and can lag months. A genuinely current forecast needs a separately verified live feed and compatible features. Actual future weather is also unavailable at forecast issuance.

First data gate: obtain daily county files, inspect completeness and elevated-event counts, and compare a persistence forecast with a simple lag model. This is a reasonable forecasting study; live-data integration raises its difficulty.

**11. Plant disease models tested outside the lab**

A gardener uploads a leaf photo and receives candidate conditions with uncertainty. Make the research question controlled-to-field generalization, rather than reporting high accuracy on a random split of clean leaf photos.

Data: the [PlantVillage maintainer](https://github.com/spMohanty/PlantVillage-Dataset) describes roughly 54,306 images and 38 crop/health classes. The [maintainer's Hugging Face card](https://huggingface.co/datasets/mohanty/PlantVillage) lists CC BY-SA 3.0 and splits grouped by leaf identity. Current image-loader behavior needs testing; path strings in the web viewer should not be assumed to mean decoded images. [PlantDoc's publisher](https://github.com/pratikkayal/PlantDoc-Dataset) supplies a possible field-image test set under CC BY 4.0, but taxonomy/label quality and internet-image provenance need review.

Choose one crop with 3–5 genuinely overlapping labels. Compare color/texture features + SVM, frozen ResNet features, and fine-tuning. Test augmentation/background-removal variants without tuning on the final external dataset.

Split PlantVillage by leaf identity and report macro-F1, calibration, and the performance drop on matched PlantDoc classes. Different photos of one leaf and background shortcuts can create misleading results. A controlled-photo benchmark does not establish reliable field diagnosis.

First data gate: resolve the loader, confirm leaf IDs, map shared classes, and review 50 external images. This is a good transfer-learning investigation if the external evaluation is central to the project.

**12. Litter detection for volunteer cleanup teams**

Volunteers upload a scene; the app highlights possible litter and lets them correct object counts. This is easier to justify than automatically deciding recyclability, which depends on local rules and contamination beyond the image labels.

Data: the [TACO paper](https://arxiv.org/abs/2003.06975) describes 1,500 original images and 4,784 annotations across 60 categories/28 supercategories. The [official repository](https://github.com/pedropro/TACO) provides COCO-style annotations, distinguishes reviewed/unreviewed submissions, and downloads images through Flickr links. The code is MIT; individual image licenses need separate checking. Current image-link success and usable archive size were not verified.

Start with a single litter class and reviewed images, then consider common container categories if counts support them. Fine-tune a pretrained detector; avoid adding segmentation until detection is working. Compare frozen-backbone and fine-tuned versions.

Measure mAP, recall by object size, and false positives on clean scenes. Group duplicate/contributor scenes where possible. Rare categories, tiny objects, occlusion, missing URLs, and limited clean negatives can be more consequential than model choice.

First data gate: test 100 image links and their license metadata, overlay annotations, and determine whether clean negatives and common categories are adequate. This is a compelling app, but its access and annotation audit should precede commitment.

**13. Reinforcement learning for energy storage control**

Build a simulator dashboard comparing rule-based and learned storage controllers. Let a user inspect load curves and performance on different buildings/climates. This is an RL study with a working interface, not a deployment controlling real equipment.

Data/environment: [CityLearn's 2020 challenge](https://www.citylearn.net/citylearn_challenge/2020.html) provides year-long hourly simulated data for nine buildings in each of four climate zones, and compares controllers against a rule-based baseline. I fetched the [current repository's zone-1 schema and building data](https://github.com/citylearn-project/CityLearn/tree/master/data/datasets/citylearn_challenge_2020_climate_zone_1): nine building definitions and 8,760 rows in one 441 KB building CSV. [Current dataset documentation](https://www.citylearn.net/guides/dataset_reference.html) explains compatible schemas/units. Simulator code is [MIT](https://github.com/citylearn-project/CityLearn/blob/master/LICENSE); verify the chosen data release's terms and pin compatible versions before implementation. No simulator was installed or run.

Start with one building and one storage action. Compare fixed schedules/rule-based control with a small RL policy; a supervised load forecast can be a useful supporting model. Do not start with multi-agent coordination, multiple device types, and custom reward engineering at once.

Evaluate held-out periods/buildings/climates, multiple seeds, and separate physical metrics such as peak demand, ramping, and net electricity use. Report any comfort constraint only if the selected environment genuinely models it. Simulator access to future files must not become privileged information for the agent.

First data gate: after approving dependencies, run a rule-based episode and measure runtime before any RL training. The data is available; integration and training stability create the risk. Keep this as a stretch direction for a team specifically interested in RL.

**14. Disaster-message triage inbox**

A volunteer coordinator reviews messages grouped into requests/needs, offers, advice, and unrelated material. Low-confidence cases go to a person; the model classifies message content, not the truth or real-world urgency of a request.

Data: [HumAID's publisher](https://crisisnlp.qcri.org/humaid_dataset.html) reports 77,196 annotated English tweets from 19 disasters. An advertised public text/label subset contains 47,868 examples; the remaining material requires a form. Some combined releases contain IDs/labels only, so verify event-wise text files before assuming no platform API is required. Downloads were not successfully fetched in this research. [Provider terms](https://crisisnlp.qcri.org/terms-of-use.html) restrict use to humanitarian research, confidentiality, and deletion obligations.

Start with TF-IDF + logistic regression/SVM; compare frozen embeddings or a compact encoder. Hold out entire disaster events and deduplicate repeated messages. Report macro-F1, request/need recall, and review workload at a fixed quality level.

Historical English social-media posts may transfer poorly to contemporary emergency messaging. Public-repository requirements make packaging restricted text inconvenient: use synthetic demo messages and retrieval instructions, subject to the data-use agreement.

First data gate: verify that text is actually available, that the terms fit the intended project/demo, and that event-held-out evaluation has enough examples. This is socially relevant but less convenient than SciFact for an unrestricted public artifact.

**15. Restaurant inspection preparation assistant**

A restaurant manager sees its historical inspection timeline and factors associated with a higher score at the next observed routine inspection. It should help review historical patterns rather than label restaurants unsafe.

Data: NYC's [DOHMH restaurant inspection dataset](https://data.cityofnewyork.us/Health/DOHMH-New-York-City-Restaurant-Inspection-Results/43nn-pn8j/about_data) is updated daily and contains citation-level rows. An unauthenticated count query returned 295,615 rows during research. The documented history is limited to currently active establishments and inspections up to three years before their latest inspection. Metadata did not provide a clear explicit license field; check NYC terms before redistributing records.

First collapse citations into inspection events. Predict the next routine initial inspection's score or threshold crossing using only prior inspections, location/cuisine, and elapsed time. Compare the previous score baseline with regression/tree ensembles; use chronological evaluation and an additional restaurant-group holdout.

Scores/violations from the target inspection are unavailable at prediction time. Predicting grade from that same inspection's score often reconstructs a grading rule rather than solving a useful task. Survivorship, placeholder dates, revisions, and irregular selection for inspection complicate interpretation. An inspection outcome is not a measured illness risk.

First data gate: count restaurants with two or more valid routine inspections after deduplication, then determine whether enough future test events remain. Choose this only if restaurant operations particularly interests you.

**16. Explainable SMS spam screening**

An app lets a user paste a message, see a spam probability and influential text patterns, and retain the message for review. The experiment could focus on calibration and robustness to spelling/formatting changes.

Data: [UCI SMS Spam Collection](https://archive.ics.uci.edu/dataset/228/sms%2Bspam%2Bcollection) advertises 5,574 examples and a roughly 199 KB download under CC BY 4.0. The official ZIP responded to HEAD successfully; actual parsed line counts remain unverified. It was published in 2011 and combines different geographic/message sources.

Compare word/character n-grams with naive Bayes, logistic regression, or SVM; embeddings are optional. Deduplicate templates before splitting. Report spam precision–recall, legitimate-message false positives, calibration, and a separate perturbation stress test. Do not treat transformed copies as independent held-out messages.

Spam labels do not establish scam/phishing detection, especially for current bank impersonation. This is easy to start and run on a CPU, but familiar. It needs a focused robustness or user-review experiment to stand out.

First data gate: inspect source/licensing and aggregate class counts/duplicates without publishing message content, then benchmark character n-grams. Keep this as a fallback rather than the default choice.

**Directions I would deprioritize now**

- **Consumer-finance complaint routing from the current CFPB API:** acquisition has changed. The [August 2026 announcement](https://www.consumerfinance.gov/about-us/newsroom/the-cfpb-to-cease-discretionary-publication-of-complaint-narratives-and-visualizations/) moves narratives to the FOIA Reading Room, and [September API notes](https://cfpb.github.io/api/ccdb/release-notes.html) document removal from the complaint API. Historical acquisition/joining needs a fresh audit; old tutorials are insufficient evidence of easy access.
- **Generic predictive maintenance on AI4I:** [UCI](https://archive.ics.uci.edu/dataset/601/ai4i%2B2020%2Bpredictive%2Bmaintenance%2Bdataset) explicitly calls it synthetic. Failure-type columns are targets and leak an overall failure label if used as features. It can demonstrate classification, but it does not provide labeled future equipment-failure trajectories or validate real downtime reduction.
- **Student final-grade prediction as early intervention:** [UCI Student Performance](https://archive.ics.uci.edu/dataset/320/student%2Bperformance) is small and its publisher warns about strong correlations between early/final grades. Without a well-defined prediction date and available fields, high accuracy says little about useful early support. Misconception feedback offers a clearer educational action.
- **Generic chatbot or uncontrolled document QA:** technically permitted by the assignment, but data, measurable benefit, and evaluation remain undefined until a narrow domain and test set are established. A specific labeled task such as SciFact retrieval provides a stronger starting point.
- **Training a GAN/diffusion model just to generate appealing images:** possible course fit, but the beneficiary and success criterion need to come first. Synthetic examples also do not replace a real independent test set.

**How to choose without committing too early**

Pick two or three domains you care about, then run a small data experiment on the top two. Access alone is not enough: confirm that the labels match the user decision, inputs would exist at prediction time, enough independent examples remain after a realistic split, and a simple baseline gives a useful comparison. Class balance, missingness, and external-test coverage may determine the choice more than the total row count.

A one-day gate should produce a schema/label audit, a clearly stated split, one baseline result if dependencies are approved, and a concrete demo sketch. Keep the idea if useful labels and evaluation survive. Narrow or drop it if it requires substantial new annotation, unavailable live inputs, restricted redistribution incompatible with the demo, or a claim that the labels cannot support. A weak baseline result can still be valuable research; an impossible evaluation is a larger problem.

For a proposal, prepare a beneficiary/problem statement, a task definition, the data/access evidence, a baseline and one extension, the held-out evaluation, an app sketch, and the largest risk with a fallback. For the progress presentation, aim for a reproducible data pipeline, baseline, and working inference flow. For the final, add one meaningful model/robustness comparison, error analysis, a dependable demo, and a clear account of how AI development tools were used.

My preference-dependent starting recommendations are:

- **Visual public-service demo:** road-damage triage; alternative: wildlife review.
- **Accessibility and compact models:** sound captions; alternative: photo-quality feedback.
- **Language and evidence:** scientific claim retrieval; alternative: math misconceptions after the access test.
- **Prediction with measured data:** building load; alternative: Jersey City bike demand.
- **Specifically interested in RL:** one-building CityLearn control, with simulation explicitly stated.

The most useful next decision is which two or three directions you would enjoy working on. Team size, existing GPU access, and whether you prefer model experimentation or application building can then refine the scope.
