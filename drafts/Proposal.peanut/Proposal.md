---
title: Counting Cyclists, Pedestrians and Cars in Street Video
subtitle: A research proposal
author: Dustin Michels
topic: Analysis Methods for Images, Text, and Unstructured Data --- Final Project
date: today
abstract: Manual counts of cyclists, pedestrians and cars are the basis of most street-redesign evaluations, but they are slow and expensive to collect. We propose a counting pipeline built from a pretrained, commercially licensed detection transformer (RF-DETR), a multi-object tracker (ByteTrack) and a small set of rules that turn tracks into counts. Using about two hours of fixed-camera video from two intersections, each filmed before and after a redesign, we will measure how detector size, input resolution, frame skipping, tracker settings, a cyclist rule and movement filters affect count accuracy against hand counts, and whether settings tuned at one intersection transfer to another. The best configuration will ship as the default in a simple local app that lets anyone count traffic in their own video.
---

<!-- DRAFT. Source: ../../proposal.md. Bib copied from research/references.bib; recopy after scripts/sync_bib.sh. -->

## Motivation

Cities judge street redesigns --- new bike lanes, narrowed crossings, signal changes --- partly by how many people walk, bike and drive through an intersection before and after. These volumes are usually counted by hand, from the curb or from video. Hand counting is slow, so studies count short windows and few sites.

Computer vision can collect the same counts from video at much lower cost [@zaki2013]. Detection-and-tracking pipelines are now standard for vehicle counting [@dai2019; @bui2020; @mandal2020], and recent work counts people and bicycles in real time on small edge devices [@gomes2022; @dossantos2026]. Two gaps remain for our use case. First, most published systems focus on vehicles, and common real-time detectors such as Ultralytics YOLO carry licenses that complicate closed-source commercial use. Second, the accuracy of a counting system depends less on the detector alone than on many downstream choices (tracking, class assignment, which objects count as traffic), and these are rarely reported or tuned systematically.

This project has two deliverables built on one shared pipeline:

1. **Research.** Find the models, settings and rules that count cars, pedestrians and cyclists most accurately, measured against hand counts.
2. **App.** Let anyone load their own video, press Run, and get counts, using the best settings found in the research.

## Related work

**Detection transformers.** DETR recast object detection as set prediction, removing hand-designed parts such as non-maximum suppression [@carion2020]; Deformable DETR made it faster to train and better on small objects [@zhu2020]. LW-DETR showed a light-weight DETR can beat YOLO models at real-time speeds [@chen2024]. RF-DETR builds on this line with a DINOv2 backbone [@oquab2023] and uses weight-sharing neural architecture search to trace accuracy--latency trade-offs for a target dataset without retraining [@robinson2025]. Its Nano to Large sizes are released under a license that permits commercial use, which makes it our detector of choice.

**Tracking.** ByteTrack associates nearly every detection box, including low-confidence ones, with existing tracks, which recovers occluded objects and reduces fragmented trajectories [@zhang2021]. Fragmentation matters directly for counting: one person split into two tracks is counted twice.

**Counting systems.** @tbl:related summarizes the closest prior work.

| Work | Road users | Detector | Setting |
| :--- | :--- | :--- | :--- |
| [@zaki2013] | Cyclists | Classical CV | Volume counts and speeds from video |
| [@bui2020] | Vehicles | Deep detector + tracker | Multi-class, multi-movement CCTV counts |
| [@mandal2020] | Vehicles | Several detector--tracker pairs | Comparison incl. weather, occlusion, low light |
| [@gomes2022] | People, bicycles | YOLO + V-IOU | Real time on Jetson Nano |
| [@dossantos2026] | Cyclists | Deep detector | Raspberry Pi 4 + Coral Edge TPU |

Table: Prior video-based counting systems {#tbl:related}

<!-- TODO: confirm detector details for dai2019 and dossantos2026 from the full text before adding/keeping them in the table. -->

## Research questions

1. How do detector size, input resolution and frame skipping trade count accuracy against processing speed?
2. Which tracker settings avoid counting one road user twice?
3. Can a simple geometric rule identify cyclists from COCO's separate `person` and `bicycle` classes [@lin2014], or does the detector need a trained `cyclist` class?
4. Which movement rules drop stationary objects (parked cars, people waiting) without missing real traffic, and how much do user-drawn road regions help?
5. Do settings tuned at one intersection work at another?

## Data

The data are about two hours of fixed-camera 1080p video from two intersections, each filmed once before and once after a redesign (@tbl:videos).

<!-- TODO: name the city and describe each redesign. -->

| Intersection | Before | After |
| :--- | ---: | ---: |
| Glen & Broadway | 30:51 | 30:55 |
| Glen & Oliver | 30:52 | 25:47 |

Table: Source video durations (min:s) {#tbl:videos}

Each video is split into nine equal blocks and one 30-second clip is drawn at random from each, so clips never overlap and cover changes in light and traffic over the whole recording. This gives 36 clips: 24 for tuning and 12 held out for the final test, with test blocks spread evenly through each video.

**Ground truth.** We hand-count cyclists, pedestrians and cars moving along or across the roads in all 12 test clips and 12 of the tuning clips. A second person counts a subset of clips so we can measure how much humans disagree; that disagreement is the accuracy target.

## Method

The pipeline has five steps (@tbl:pipeline). Detection is the slow step, so its raw output is cached; every later step re-runs in seconds, which makes large parameter sweeps cheap.

| Step | What it does | What the research varies |
| :--- | :--- | :--- |
| Detect | Find cars, people and bicycles in each frame with pretrained RF-DETR | Model size, resolution, frames skipped, confidence threshold |
| Track | Link detections across frames with ByteTrack | Track buffer length, matching thresholds |
| Classify | Give each track one class; a person riding a bicycle becomes a cyclist | Geometric rule vs. a trained `cyclist` class |
| Filter | Keep only road users that move, optionally only inside drawn road regions | Minimum displacement; whole frame vs. road regions |
| Count | Tally tracks per class (and per road) | --- |

Table: Pipeline steps and the parameters studied at each {#tbl:pipeline}

**Experiments.** We start from a baseline with default settings, then tune one step at a time in pipeline order: detector, tracker, cyclist rule, movement rules, road regions. A `cyclist` class is fine-tuned only if the rule falls short; RF-DETR is designed to fine-tune on small datasets [@robinson2025], so a few hundred labelled frames drawn from tuning clips should suffice. Finally, we tune on one intersection and test on the other. To avoid overfitting the small tuning set, we prefer the simplest setting whose error is within noise of the best, and touch the test set only once.

## Evaluation

For clip $i$ and class $c$, let $\hat{y}_{ic}$ be the system count and $y_{ic}$ the hand count. We report the mean absolute error and the signed bias across the $n$ clips:

$$
\mathrm{MAE}_c = \frac{1}{n} \sum_{i=1}^{n} \left| \hat{y}_{ic} - y_{ic} \right|,
\qquad
\mathrm{Bias}_c = \frac{1}{n} \sum_{i=1}^{n} \left( \hat{y}_{ic} - y_{ic} \right)
$$ {#eq:metrics}

Bias in @eq:metrics shows whether the system over- or under-counts. We also report processing time per minute of video and bootstrap confidence intervals over clips.

**Error analysis.** For the worst clips we label each counting mistake by cause --- missed detection, track split, wrong class, stationary object counted --- to show which pipeline step limits accuracy.

## Application

The app reuses the pipeline directly. The user loads a video, presses Run, sees counts, optionally draws road regions to count per road, and downloads a CSV and an annotated video. The first version is a Gradio app that runs locally and opens in the browser: it is pure Python, uses the local GPU, and the video never leaves the machine, which matters for street footage of the public. Hosting it online or packaging it as a desktop app is deferred until the intended users are clear.

A stretch goal is to suggest road regions automatically from where traffic actually moves, for the user to accept or delete.

## Future directions

Two questions are out of scope for the course project but matter for a product. **Robustness:** counts should hold up under lower video quality, poor lighting and camera shake; synthetic corruptions in the style of ImageNet-C [@hendrycks2019] would let us test this without new footage. **Edge deployment:** counting on the camera itself would avoid storing video at all, and prior systems show this is feasible on low-power hardware [@gomes2022; @dossantos2026]; RF-DETR Nano is the natural candidate.

## Timeline

| Week | Research | App |
| :--- | :--- | :--- |
| 1 | Build pipeline; start hand counts | --- |
| 2 | Finish hand counts; baseline | Load, Run, counts |
| 3 | Detector and tracker experiments | Road drawing; CSV |
| 4 | Cyclist and movement experiments; roads | Annotated video |
| 5 | Fine-tuning (if needed); cross-site test; error analysis | Best settings as defaults |
| 6 | Final test; write-up | Polish; demo |

Table: Six-week plan {#tbl:timeline}

The research is the graded part; if time runs short, the app is cut back to load, Run, CSV.

## Risks

- **Few cyclists in the clips**, so cyclist error is noisy. Check early, add bike-heavy clips, report intervals.
- **Cyclists also counted as pedestrians.** Handled by the cyclist rule or a trained class.
- **Parked cars or lingering people counted.** Handled by movement rules and road regions.
- **Overfitting a small tuning set.** One step at a time; a single use of the held-out test set.
- **Licensing.** Only models and libraries that allow closed-source commercial use: RF-DETR Nano to Large, ByteTrack, supervision, Gradio. No Ultralytics YOLO.
