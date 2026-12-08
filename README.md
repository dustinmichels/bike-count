# Bike Count

I am building a computer-vision tool to count number of bikes, cars, and pedestrians in a given area.

It's for my final project in a machine learning class.

The goal is to conduct experiments and critically design the best system.

## Approach

Detector: [RF-DETR](https://github.com/roboflow/rf-detr) from Roboflow. This may become a commercial product, so every model and library must allow closed-source commercial use.

Pipeline: RF-DETR detections → tracker → counting line.

- The pretrained weights (trained on COCO) already detect `bicycle`, `person` and `car`, so the pipeline runs before any labelling.
- COCO has no "cyclist" class. Either pair each `person` box with a `bicycle` box, or fine-tune a `cyclist` class so parked bikes and pedestrians walking bikes aren't counted as cyclists.
- Start with the Medium or Large size. Video is processed offline, so speed matters less than accuracy. Raise the input resolution if distant bikes are missed.
- Tracker: `ByteTrackTracker` from Roboflow's `trackers` package (Apache 2.0). `supervision` removed its built-in `sv.ByteTrack` in 0.31.0. Count with `sv.LineZone` from `supervision` (MIT).

## Licensing rules

| Allowed                                       | License    |
| --------------------------------------------- | ---------- |
| `rfdetr` package                              | Apache 2.0 |
| RF-DETR detection: Nano, Small, Medium, Large | Apache 2.0 |
| RF-DETR segmentation: all sizes               | Apache 2.0 |
| `supervision`                                 | MIT        |
| `trackers`                                    | Apache 2.0 |

| Not allowed                                         | Why                                                                         |
| --------------------------------------------------- | --------------------------------------------------------------------------- |
| RF-DETR Atto, Femto, Pico, XL, 2XL (`rfdetr[plus]`) | Platform Model License 1.0: usable only while paying for a Roboflow plan    |
| Ultralytics YOLO (YOLOv8, YOLO11, YOLO26, …)        | AGPL-3.0: requires open-sourcing the product or buying a commercial license |

Apache 2.0 requires keeping the license and copyright notices and marking any files you change. Source: [RF-DETR license page](https://roboflow.com/model-licenses/rf-detr). Not yet checked: the licenses of the COCO images behind the pretrained weights. Get legal review before selling.
