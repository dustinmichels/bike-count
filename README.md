# Bike Count

I am building a computer-vision tool to count number of bikes, cars, and pedestrians in a given area.

It's for my final project in a machine learning class.

The goal is to conduct experiments and critically design the best system.

## Data

Original video files are here: https://drive.google.com/drive/folders/1YW-8rCr3flbPVk7ckhywmAxfii2zlpri?usp=sharing

### Hand counts

`hand-count/` is a small Vue app for counting the clips in `vid_samples/` by hand (needs [Bun](https://bun.sh)):

```sh
cd hand-count && bun install && bun run dev   # http://localhost:5173
```

- Switch between **Train** and **Test** at the top of the sidebar; the bar below shows how many clips in that set are counted.
- Pick a clip, play it, and press **B** (cyclist), **P** (pedestrian), **C** (car), **M** (motorcycle), **U** (bus) or **T** (truck) as each one passes. **Z** undoes, Space plays/pauses, ←/→ seek 2 s. Click **Mark as counted** when done; on a clip with count lines, click **Done with &lt;street&gt;** for each line instead. A clip gets its green check once every line is done.
- Click a logged count to jump the video to it. In the box that opens, drag the slider to move the count's time, or press **X** to delete it.
- If the clip's video has [count lines](#count-lines), count one line at a time: pick it above the video (or press **1**–**9**), and only that line is shown and counted. Each count stores the line's name in `events.gate`. Counts whose line was later renamed or deleted appear under **Other**.
- Each count saves at once to `data/hand_counts.sqlite` with the video time it was recorded at, so a count can be checked against the pipeline's detections.

`mise run counts` prints a table of what's been marked done, with one row per clip and count line (done lines are in `lines_done`; clips without lines use `clips.done`) and one column per class. It runs `scripts/counts.sql` in [DuckDB](https://duckdb.org), which reads the SQLite file and `vid_samples/manifest.csv` directly. A done row with all zeros means nothing passed. For ad-hoc queries:

```sh
duckdb -c "ATTACH 'data/hand_counts.sqlite' AS hc (TYPE sqlite, READ_ONLY); SELECT * FROM hc.events"
```

### Roads

Click **Draw roads** in the hand-count sidebar (or open http://localhost:5173/#gates). Pick one of the four source videos, click the corners of one road's lanes, click the first corner to close it, and type the street name. Leave the middle of the intersection out and a small gap between roads. Drag a corner to move it. Roads save at once to `data/gates/<video>.json` in source-video pixels:

```json
{
  "source": "video/glen-broadway/after_glen-broadway.mp4",
  "size": [
    1920,
    1080
  ],
  "gates": [
    {
      "name": "Broadway",
      "polygon": [
        [
          412,
          630
        ],
        [
          980,
          655
        ],
        [
          1010,
          760
        ],
        [
          380,
          720
        ]
      ]
    }
  ]
}
```

Clips are cut from the same camera at the same resolution, so the roads apply unchanged. The hand-count view draws them over each clip, and `scripts/make_samples.sh` copies them next to every clip as `vid_samples/<split>/<clip>.json` (re-running it only refreshes these; existing clips are not re-encoded).

## Approach

Detector: [RF-DETR](https://github.com/roboflow/rf-detr) from Roboflow. This may become a commercial product, so every model and library must allow closed-source commercial use.

Pipeline: RF-DETR detections → tracker → road polygons.

- The pretrained weights (trained on COCO) already detect `bicycle`, `person` and `car`, so the pipeline runs before any labelling.
- COCO has no "cyclist" class. Either pair each `person` box with a `bicycle` box, or fine-tune a `cyclist` class so parked bikes and pedestrians walking bikes aren't counted as cyclists.
- Start with the Medium or Large size. Video is processed offline, so speed matters less than accuracy. Raise the input resolution if distant bikes are missed.
- Tracker: `ByteTrackTracker` from Roboflow's `trackers` package (Apache 2.0). `supervision` removed its built-in `sv.ByteTrack` in 0.31.0. Count with `sv.PolygonZone` from `supervision` (MIT): a track counts on a road once its bottom centre has been inside for a few frames and moved there, and its first and last roads give the turn (from → to).

## Licensing rules

| Allowed | License |
| --- | --- |
| `rfdetr` package | Apache 2.0 |
| RF-DETR detection: Nano, Small, Medium, Large | Apache 2.0 |
| RF-DETR segmentation: all sizes | Apache 2.0 |
| `supervision` | MIT |
| `trackers` | Apache 2.0 |

| Not allowed | Why |
| --- | --- |
| RF-DETR Atto, Femto, Pico, XL, 2XL (`rfdetr[plus]`) | Platform Model License 1.0: usable only while paying for a Roboflow plan |
| Ultralytics YOLO (YOLOv8, YOLO11, YOLO26, …) | AGPL-3.0: requires open-sourcing the product or buying a commercial license |

Apache 2.0 requires keeping the license and copyright notices and marking any files you change. Source: [RF-DETR license page](https://roboflow.com/model-licenses/rf-detr). Not yet checked: the licenses of the COCO images behind the pretrained weights. Get legal review before selling.

## References

Sources live in the Zotero collection `bike-computer-vision`. `research/references.bib` is generated from it: run `scripts/sync_bib.sh` after changing the collection (Zotero must be running with its local API enabled).
