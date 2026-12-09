# Proposal: Counting Cyclists, Pedestrians and Cars in Street Video

Two deliverables, built on one shared pipeline:

- **A. Research** (course project for _Analysis Methods for Images, Text, and Unstructured Data_): find the models, settings and rules that count cars, pedestrians and cyclists most accurately, measured against hand counts.
- **B. App**: anyone uploads their own video, presses **Run**, and gets counts. It uses the best settings found in A.

```mermaid
flowchart LR
  V[Video] --> D[Detect] --> T[Track] --> C[Classify] --> F[Filter] --> N[Counts]
  N --> A[A. Research<br/>compare settings to hand counts]
  N --> B[B. App<br/>upload, Run, download]
  A -->|best settings| B
```

## Pipeline

| Step | What it does | What the research varies |
| --- | --- | --- |
| Detect | Find cars, people and bicycles in frames with RF-DETR (pretrained, commercial-use licence) | Model size, image resolution, frames skipped, confidence |
| Track | Follow each object across frames (ByteTrack) | How long a lost object is remembered, matching thresholds |
| Classify | Give each track one class; a person riding a bicycle becomes a cyclist | The cyclist rule, versus training a cyclist class |
| Filter | Keep only road users that move; drop parked cars, people waiting, kids playing in one corner. Optionally, only count users on roads the user drew | How far something must move; roads versus whole frame |
| Count | Tally per class (and per road) | Nothing |

Detection is the slow step, so its results are saved. Every later step can be re-run in seconds, which makes large parameter sweeps cheap for the research and makes the app re-count instantly when a user draws a road.

## Part A. Research

**Questions**

1. How do model size, resolution and frame skipping trade accuracy against speed?
2. Which tracker settings avoid counting one person twice?
3. Can a simple rule identify cyclists, or does the model need training?
4. Which movement rules drop stationary objects without missing traffic? How much do drawn roads help?
5. Do settings tuned at one intersection work at another?

**Data.** About 2 hours of fixed-camera video from two intersections, each filmed before and after a redesign. Cut into 36 thirty-second clips: 24 for tuning, 12 held out for the final test.

**Ground truth.** Hand counts of cyclists, pedestrians and cars moving along or across the roads, for the 12 test clips and 12 tuning clips. A second person counts some clips to measure how much humans disagree.

**Experiments.** Start from a baseline (default settings), then tune one step at a time, in pipeline order: detector, tracker, cyclist rule, movement rules, roads. Train a cyclist class only if the rule falls short. Finally, tune on one intersection and test on the other. To avoid fitting the small tuning set, prefer the simplest setting that is close to the best, and use the test set only once.

**Measures.** Count error per clip and class, whether the system over- or under-counts, processing time per minute of video, and confidence intervals. Human disagreement sets the target.

**Error analysis.** For the worst clips, sort each mistake by cause (missed detection, one person split into two tracks, wrong class, parked car counted) to show which step limits accuracy.

## Part B. App

**What the user does:** upload a video → press Run (progress bar) → see counts → optionally draw road outlines to count per road → download a CSV, and optionally a video with the detections drawn on it.

**Web or desktop.** Start with a Gradio app that runs on the user's own computer and opens in the browser. It's all Python, reuses the pipeline directly, uses the computer's GPU, and the video never leaves the machine. The same app can later be hosted online (no install, but needs a paid GPU server and users upload street video of the public) or packaged as a desktop app (one-click install, but a very large download). Decide once it's clear who the users are.

**Stretch goal:** suggest roads automatically from where traffic actually goes, for the user to accept or delete.

## Timeline

| Week | Research | App |
| --- | --- | --- |
| 1 | Build the pipeline; start hand counts |  |
| 2 | Finish hand counts; baseline | Upload → Run → counts |
| 3 | Detector and tracker experiments | Drawing roads, CSV |
| 4 | Cyclist and movement experiments; roads | Annotated video |
| 5 | Training (if needed); new-intersection test; error analysis | Best settings as defaults; stretch goal |
| 6 | Final test; write-up | Polish; demo |

The research is the graded part: if time runs short, the app is cut back to upload → Run → CSV.

## Risks

- **Few cyclists in the clips**, so cyclist error is noisy: check early, add bike-heavy clips, report intervals.
- **Cyclists also counted as pedestrians**: cyclist rule, or training.
- **Parked cars or lingering people counted**: movement rules and roads.
- **Overfitting a small tuning set**: one step at a time, held-out test set.
- **Licensing**: only libraries and models that allow commercial use (RF-DETR Nano to Large, ByteTrack, supervision, Gradio); no Ultralytics YOLO.
