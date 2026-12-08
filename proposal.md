# Research Proposal: Counting Cyclists, Pedestrians and Cars from Fixed Intersection Video with RF-DETR

## 1. Question

How accurately can an open, commercially licensed detector (RF-DETR), combined with a tracker and counting lines, count bicycles, pedestrians and cars **moving through** an intersection? Which design choices reduce counting error the most?

**Scope: moving road users only.** We count cars, cyclists and pedestrians travelling along or across the streets. We do **not** count objects that stay in one part of the frame: parked cars at the curb, people standing at a bus stop, kids playing in a park. A detector sees all of these, so excluding them is the job of the counting geometry (Section 4.2), not the detector.

1. How far does the pretrained COCO model get, with no labelling?
2. Does a simple rule ("a person overlapping a bicycle is a cyclist") fix the cyclist/pedestrian confusion, or is fine-tuning needed?
3. Which counting geometry (center cross, per-road lines, road mask) best separates moving traffic from stationary objects?
4. How much do model size, input resolution, tracker settings and line parameters matter?
5. Does a system tuned on one intersection work at the other?
6. How well does it hold up under worse video: low resolution or bitrate, night and rain, a shaking camera?
7. Can it run on a small device at the camera, so that no video leaves the site?

## 2. Data

Four fixed-camera recordings at two intersections, each filmed before and after (about 2 hours total, 1920×1080; see `notes/video.md`). `scripts/make_samples.sh` cuts 36 non-overlapping 30-second clips (`vid_samples/manifest.csv`):

| Split | Clips per video | Total clips | Footage |
| --- | --- | --- | --- |
| train | 6 | 24 | 12 min |
| test | 3 | 12 | 6 min |

Test clips are spread through each recording, so they cover changes in light and traffic over time.

**Train/test leakage across a recording:** clips from the same video share the camera angle, background and weather. Test error on these clips measures performance _at a known camera_. Experiment E6 (leave one intersection out) measures performance at a new camera.

## 3. What gets hand-counted

The counting system needs **counts**. Fine-tuning needs **boxes**. These are separate labelling jobs.

| Data | Label | Needed? | Why |
| --- | --- | --- | --- |
| 12 test clips | Counts per class and road | **Always** | Only ground truth for the final error. Never tune on these. |
| Train clips (dev set) | Counts per class and road | **Yes, if you tune any setting** | Choosing the threshold, line or tracker settings by looking at test error makes the test score optimistic. Tune on a dev set. |
| Frames pulled from train clips | Bounding boxes | **Only for fine-tuning (E5)** | RF-DETR trains on boxes, not counts. |
| Frames pulled from test clips | Bounding boxes | Optional | Gives detection mAP on held-out frames. Count error on test clips is the main metric either way. |

**Recommendation:** hand-count all 12 test clips plus 12 of the 24 train clips (3 per video) as the dev set. That's 24 clips, or 12 minutes of video. The other 12 train clips can be counted later if dev error is too noisy to choose between settings. Boxes are labelled only if E5 goes ahead.

### Counting protocol (the human and the machine must follow the same rule)

The ground truth is defined by what we care about (moving traffic), not by one line layout, so every geometry variant in E3 is scored against the same hand counts.

- **Count a road user once if it moves through the scene**: its centre crosses the vertical or horizontal center line of the frame during the clip. Someone who crosses both lines, or crosses back and forth, still counts once.
- **Don't count stationary objects**, even if they sit on a line: parked cars, people waiting, people playing in the park. A parked car that pulls out and drives off _does_ count; a moving car that parks counts if it crossed a line before stopping.
- Tag each count with the **road** it was on (e.g. `broadway_nb`, `glen_sidewalk_w`; one fixed list per video in `zones.json`). This lets per-road variants (Section 4.2) be scored against the matching subset.
- Classes:
  - `cyclist`: a person riding a bicycle. Someone walking a bike counts as `pedestrian`.
  - `pedestrian`: anyone on foot.
  - `car`: cars, vans and pickups. Decide up front whether buses, trucks and motorcycles get their own classes or are left out, and write that down.
- Record counts in a CSV with columns `file,class,road,count`. Have a second person count about 4 clips to measure how much human counts differ. That difference is the floor for machine error.
- Render each clip with the center cross drawn on it (one pass with `sv.LineZoneAnnotator` or ffmpeg `drawbox`) so counters see the same lines the machine uses.
- Tip: play each clip once per class at 0.5× speed with a tally counter. It's faster and more accurate than counting all classes in one pass.

## 4. Method

### 4.1 Pipeline

```mermaid
flowchart LR
  F[video frame] --> D[RF-DETR detections] --> R[class filter / cyclist rule] --> T[ByteTrackTracker] --> Z[road mask, optional] --> L[center-cross LineZones] --> C[unique track IDs per class]
```

**RF-DETR has no counting tool of its own.** It detects objects and fine-tunes. Counting comes from Roboflow's other open packages: `trackers` gives each object an ID across frames, and `supervision`'s `LineZone` / `PolygonZone` decide which IDs crossed a line or sit inside a region. All three are installed (`rfdetr 1.13`, `trackers 2.7`, `supervision 0.32`).

### 4.2 Counting geometry: only moving objects

A line crossing already ignores most stationary objects: a parked car never changes sides of a line. The geometry is built around that.

**Default: center cross.** Two `LineZone`s through the middle of the frame, one vertical, one horizontal. Traffic on either street, and pedestrians on the crosswalks, must cross at least one of them to pass through the intersection. A track counts once, the first time it crosses either line, so a car turning across both lines isn't counted twice.

**Guards against stationary objects that sit on a line** (a parked car straddling the line, a child playing near it):

| Guard | What it stops | Parameter |
| --- | --- | --- |
| `minimum_crossing_threshold` | Box jitter flipping a parked car from side to side | consecutive frames on the new side (try 1, 3, 5, 10) |
| Count each track ID once | Someone milling back and forth over the line | always on |
| Minimum displacement | A tracked object that crosses but barely moves overall | track must travel ≥ _d_% of the frame diagonal (try 0, 5, 10) |
| Road mask (`sv.PolygonZone`) | Anything off the street: park, yards, parking lot | polygon per road, `BOTTOM_CENTER` anchor |

**Later: per-road selection.** A small click tool (OpenCV `setMouseCallback` on the first frame of each video) draws one polygon per road and saves it to `zones.json`. Turning on one or more polygons restricts counting to people using those roads. The same polygons give the `road` tag for the hand counts, so a per-road count can be scored directly.

```python
import supervision as sv
import numpy as np
from rfdetr import RFDETRMedium
from trackers import ByteTrackTracker

cfg = {...}  # one run = one config dict, see 4.3
info = sv.VideoInfo.from_video_path(clip)
w, h = info.resolution_wh
tracker = ByteTrackTracker(
    frame_rate=info.fps
)  # clips run at 30 or 23.976 fps; set per clip
kw = dict(
    triggering_anchors=[sv.Position.CENTER], minimum_crossing_threshold=cfg["min_cross"]
)
lines = [
    sv.LineZone(sv.Point(w // 2, 0), sv.Point(w // 2, h), **kw),  # vertical
    sv.LineZone(sv.Point(0, h // 2), sv.Point(w, h // 2), **kw),
]  # horizontal
roads = [
    sv.PolygonZone(p, triggering_anchors=[sv.Position.BOTTOM_CENTER])
    for p in cfg["road_polygons"]
]  # empty list = whole frame

counted = {}  # tracker_id -> class_id, first crossing wins
for dets in cached_detections(clip, cfg):  # see 4.3
    dets = tracker.update(dets)
    if roads:
        dets = dets[np.any([z.trigger(dets) for z in roads], axis=0)]
    for lz in lines:
        crossed_in, crossed_out = lz.trigger(dets)
        hit = crossed_in | crossed_out
        for tid, cid in zip(dets.tracker_id[hit], dets.class_id[hit]):
            counted.setdefault(tid, cid)
# then drop tracks under the minimum displacement, and tally counted by class
```

`predict` also accepts `ClassThresholds({"bicycle": 0.3}, default=0.5)`, so a rare class can have a lower threshold.

### 4.3 Experiment harness: set up once, then sweep

Detection is almost all of the runtime; tracking, masks and lines take seconds. So the harness splits the two:

1. **Cache detections.** For each clip × model size × resolution, run RF-DETR once at a low threshold (0.2) and save boxes, scores and class IDs per frame to `cache/<model>_<res>/<clip>.npz`. Re-threshold on load. This is the only slow step, and it runs once per detector variant.
2. **Config per run.** A run is a dict: model, resolution, per-class thresholds, cyclist rule on/off, tracker settings, line layout, `min_cross`, minimum displacement, road polygons. Hash it to name the run.
3. **Replay and score.** Replay cached detections through tracker → mask → lines for every dev clip, compare to the hand counts, and append one row per run (config + error per class) to `results/runs.csv`.
4. **Sweep.** Loop over a grid of configs. Because replays take seconds, a few hundred combinations of tracker and line settings are cheap. Sweep one group of settings at a time (E3, E4) rather than everything at once, so the effect of each is readable.
5. **Inspect failures.** For the worst clips, render the video with boxes, track IDs and lines drawn (`sv.BoxAnnotator`, `sv.LabelAnnotator`, `sv.LineZoneAnnotator`) and look at what was missed or double-counted before tweaking further.

`trackers` also has a built-in tuner (`trackers[tune]`); try it on the tracker settings once the harness works.

### 4.4 Fine-tuning RF-DETR (E5)

1. Install the training extras: `uv add "rfdetr[train,loggers]"` (not installed yet).
2. Pull frames from the train clips, for example one every 1–2 s, giving 300–1000 frames. Oversample frames that contain cyclists.
3. Label boxes for `cyclist`, `pedestrian` and `car`. Use an open-source tool you run yourself, such as CVAT (MIT) or Label Studio (Apache 2.0), or Roboflow Annotate. To save time, load the pretrained model's predictions as draft boxes and correct them.
4. Export in COCO format. RF-DETR expects this folder layout:
   ```
   dataset/
     train/_annotations.coco.json + images
     valid/_annotations.coco.json + images
     test/_annotations.coco.json  + images   # optional
   ```
   **Split by clip, not by frame.** Frames next to each other look almost the same, so a frame-level split leaks.
5. Train:
   ```python
   model = RFDETRMedium()
   model.train(
       dataset_dir="dataset",
       epochs=50,
       batch_size="auto",
       output_dir="runs/medium_ft",
       device="mps",
   )  # or "cuda" on a GPU machine
   ```
   The number of classes is read from the dataset. Run the same pipeline with `RFDETRMedium(pretrain_weights="runs/medium_ft/checkpoint_best_total.pth")`.

Training on Apple MPS will be slow. Plan on a CUDA GPU, such as a university cluster or Colab, if runs take hours. Check the name of the checkpoint file in `output_dir` after the first run.

### 4.5 Robustness: worse video, light and camera shake

The four recordings are easy: a steady camera, good resolution and similar conditions. A deployed tool will see compressed streams, night, rain, glare and cameras that sway in the wind. We test this two ways.

**Synthetic stress tests (cheap, start here).** Apply a degradation to the dev clips with ffmpeg or OpenCV and rerun the pipeline. The objects don't change, so **the existing hand counts stay valid** and no new labelling is needed. Each degradation has a strength knob, so we can plot count error against strength and see where the system breaks.

| Degradation | How | Strength levels |
| --- | --- | --- |
| Low resolution | downscale, then upscale back | 1080p, 720p, 480p, 360p |
| Compression | re-encode with x264 | CRF 23, 30, 35, 40 |
| Dark / low contrast | gamma and brightness | gamma 1.0, 1.5, 2.0, 2.5 |
| Sensor noise | Gaussian noise | σ = 0, 5, 10, 20 |
| Motion blur | horizontal blur kernel | 0, 5, 9, 15 px |
| Camera shake | random per-frame shift and rotation, smoothed over time | 0, 5, 15, 30 px |

Synthetic darkness is not real night: headlight glare, streetlight halos and infrared cameras switching to black-and-white look different. So the second test uses real footage.

**Real hard footage (later).** Record or collect clips at night, in rain, and from a cheaper camera. Hand-count a small set (for example 8 clips) and keep it separate from the main test set as a "hard" set.

**Camera shake needs its own fix.** Lines and road polygons are in pixel coordinates. If the camera moves, a parked car shifts relative to the line and can be counted as crossing. Fixes, cheapest first:

1. `minimum_crossing_threshold` and minimum displacement (Section 4.2) already reject small back-and-forth motion.
2. **Stabilise the coordinates, not the frames.** Each frame, match features against a reference frame (OpenCV ORB + `estimateAffinePartial2D`) and map the detection boxes into the reference frame before tracking and counting. This is cheaper than warping every frame and keeps the lines and polygons where they were drawn.
3. Re-match against the reference frame every few minutes, so a camera that slowly drifts or gets bumped doesn't need its lines redrawn.

**If error rises:** add degraded and night frames to the fine-tuning set (E5), with the same degradations as training augmentation, and allow different confidence thresholds for day and night.

### 4.6 Running on the edge for privacy

**Goal:** the video never leaves the camera site. The device keeps frames only in memory, discards each one after processing, and sends out nothing but counts per time bucket: `timestamp_15min,road,class,count`. There are no stored frames, faces or licence plates, and track IDs exist only in memory. This also cuts bandwidth to a few bytes per minute.

**What makes it feasible:**

- **Smaller models.** `RFDETRNano` and `RFDETRSmall` are installed (Apache 2.0). E2 already measures how much accuracy they lose.
- **Export.** `model.export(format="onnx")` makes a single `.onnx` file for ONNX Runtime (MIT) on any CPU. `model.export(format="tensorrt")` builds an engine for NVIDIA GPUs such as a Jetson Orin, with FP16 or INT8 (INT8 needs about 100 calibration frames from our own cameras).
- **Lower frame rate.** Counting doesn't need 30 fps. Processing every 2nd or 3rd frame cuts compute by the same factor. This can be tested for free on the detection cache by skipping frames during replay. Set the tracker's `frame_rate` to the reduced rate.
- **Lower resolution or cropping** to the road polygons.

**Hardware candidates**, in order of effort: a laptop CPU with ONNX Runtime (the baseline), NVIDIA Jetson Orin Nano with TensorRT, or Raspberry Pi 5 with an AI accelerator (support for RF-DETR's transformer layers on those accelerators is not checked).

**The device has to keep up in real time:** detection plus tracking must take less than one frame interval at the chosen frame rate. If it can't, the system drops frames, which looks to the tracker like a lower frame rate. Measure throughput on the device. Also check that accuracy after export (ONNX, FP16, INT8) matches the PyTorch model on the dev set.

**Licensing:** ONNX Runtime is MIT. TensorRT and JetPack are free but under NVIDIA's proprietary licence. Check its redistribution terms before shipping a product built on it.

## 5. Experiments

Compare every variant on the dev set. Run only the chosen settings on the test set, once.

| ID | Variant | Labels needed | Question |
| --- | --- | --- | --- |
| E0 | Pretrained RF-DETR Medium, COCO classes, default tracker, center cross, `person` → pedestrian | counts | Baseline |
| E1 | E0 + cyclist rule (a `person` box overlapping a `bicycle` box becomes `cyclist`; skip parked bikes) | counts | Can a rule do the job of fine-tuning? |
| E2 | Model size (Nano / Small / Medium / Large) × resolution | counts | Trade-off between accuracy and speed. Distant bikes are small. |
| E3 | Counting geometry: center cross vs. one hand-drawn line per road vs. center cross + road masks; with/without minimum displacement | counts | Which layout excludes parked and lingering objects without missing moving ones? |
| E4 | Parameter sweep on the chosen geometry: confidence threshold (per class), `minimum_crossing_threshold`, `lost_track_buffer`, `track_activation_threshold`, line offset from center | counts | How sensitive is the count to settings? |
| E5 | Fine-tuned with a `cyclist` class | counts + boxes | Is labelling boxes worth the time? |
| E6 | Tune or fine-tune on Glen–Broadway, test on Glen–Oliver (and the reverse) | counts (+ boxes) | Does it work at a new camera? |
| E7 | Robustness: synthetic degradations at increasing strength (Section 4.5); with/without coordinate stabilisation for shake; later, the real hard set | counts (existing; + hard set) | Where does accuracy break down, and does stabilisation fix shake? |
| E8 | Edge: Nano/Small exported to ONNX / TensorRT (FP16, INT8), every 1st / 2nd / 3rd frame, on the target device | counts | Real-time throughput and accuracy lost after export and frame skipping |

E2 needs new detection caches; E3, E4 and E8's frame skipping replay existing caches and run in seconds per config. E7 needs one new cache per degradation level, so start with 2–3 levels per degradation.

Optional, if the before/after recordings show a street redesign: report counts per hour before and after from the best system, with error bars taken from its test error. With road masks, this can be reported per road.

## 6. Metrics

- **Main metric:** mean absolute count error per clip, for each class. Report mean absolute percentage error too, but bikes may number 0–2 per clip, so percentages will be unstable.
- **Bias:** signed error (machine minus human) summed over all test clips. Overcounting and undercounting matter differently for traffic studies. Overcounting is the expected sign of stationary objects leaking in.
- **Total error:** |sum of machine counts − sum of human counts| / sum of human counts over all test clips, per class. Errors on single clips can cancel out over a whole recording.
- **Per-road error** (road-mask variants): same metrics against the `road`-tagged subset of the hand counts.
- **Detection (E5):** mAP@50 on held-out frames, to separate detector errors from tracker errors.
- **Human baseline:** disagreement between two human counters (Section 3).
- **Uncertainty:** with 12 test clips, use bootstrap confidence intervals over clips. Don't claim a difference between variants when the intervals overlap.
- **Robustness curves (E7):** count error against degradation strength, per class.
- **Edge (E8):** frames per second on the device, and count error compared with the PyTorch model at full frame rate.

## 7. Risks

| Risk | Mitigation |
| --- | --- |
| Few cyclists in test clips → noisy bike error | Check counts early. If bikes are rare, cut more or targeted clips for bikes, and report bike error with confidence intervals. |
| Cyclist counted twice (`person` + `bicycle`) | E1 rule; E5 `cyclist` class |
| Parked car or lingering person sits on a center line and gets counted | `minimum_crossing_threshold`, minimum displacement, road masks (E3) |
| Center line misses traffic that turns before reaching it, or runs through a park | Compare against per-road lines (E3); shift the line off center (E4) |
| ID switches cause double counts in crowds or when objects are hidden | Count each track ID once; tune the tracker (E4); a new ID after a switch can still double-count, so check it in failure videos |
| Sweeping hundreds of configs overfits the 12 dev clips | Sweep one group at a time; prefer the simplest setting within the bootstrap interval of the best; test set used once |
| Frame rate differs between videos; `before_glen-oliver` may have a variable frame rate | Set `frame_rate` per clip; tracker buffers count time, not frames |
| Camera moved between before and after | Separate lines and road polygons per video |
| Licensing (commercial use) | Use only Apache 2.0 / MIT parts (see README). Don't use `rfdetr[plus]` models or Ultralytics. Check the COCO image licenses before selling. |
| Video is worse than the four test recordings | Synthetic stress tests and a real hard set (E7); degradation augmentation during fine-tuning |
| Camera shake or drift produces false crossings | Stabilise detection coordinates against a reference frame (Section 4.5) |
| Edge device too slow for real time | Smaller model, INT8, frame skipping, crop to road polygons (E8) |
| Privacy: frames or IDs leak from the device | Process in memory only, send only aggregate counts; no video storage in the edge build |

## 8. Timeline

| Week | Work |
| --- | --- |
| 1 | Write the counting protocol, render clips with the center cross, hand-count 12 test + 12 dev clips with road tags, measure human agreement |
| 2 | Build the harness (detection cache, config → replay → score → `runs.csv`); E0, E1 |
| 3 | E2 (new caches), E3 geometry, E4 parameter sweeps on the dev set; road polygon click tool |
| 4 | Label boxes and fine-tune (E5) if E1 cyclist error is still high |
| 5 | E6, E7 synthetic stress tests, E8 on a laptop CPU (ONNX) |
| 6 | E8 on an edge device if available, run once on the test set, write up |
