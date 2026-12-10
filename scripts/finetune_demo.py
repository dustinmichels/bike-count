"""Demo: fine-tune RF-DETR with `cyclist` and `scooter` classes.

  uv run scripts/finetune_demo.py build    # sample frames, pre-label them, write a COCO dataset
  uv run scripts/finetune_demo.py train    # fine-tune RF-DETR Nano on it
  uv run scripts/finetune_demo.py preview  # draw the fine-tuned model's boxes on validation frames

`build` labels frames with pretrained RF-DETR (COCO classes), then:
  person + bicycle    -> cyclist   (one box around both)
  person + skateboard -> scooter   (COCO has no scooter class, so kick scooters are mostly missed)
  other person        -> pedestrian
  car / bus / truck   -> car
  unridden bike/board -> dropped, so the model learns parked bikes are background
These are draft labels. Import cache/riders/<split>/_annotations.coco.json into CVAT or Label Studio,
fix the boxes, draw the missing scooters, and export back before training for real.
"""

import argparse
import shutil
from pathlib import Path

import cv2
import numpy as np
import supervision as sv

from bike_count.track import covered

ROOT = Path(__file__).resolve().parent.parent
CLIPS = sorted((ROOT / "vid_samples/train").glob("*.mp4"))
DATASET = ROOT / "cache/riders"
RUN = ROOT / "cache/runs/riders"
CLASSES = ["pedestrian", "cyclist", "scooter", "car"]
PEDESTRIAN, CYCLIST, SCOOTER, CAR = range(4)
# COCO category ids, as returned by pretrained RF-DETR
COCO_PERSON, COCO_BICYCLE, COCO_SKATEBOARD = 1, 2, 41
COCO_VEHICLES = [3, 6, 8]  # car, bus, truck


def to_riders(det: sv.Detections, min_cover: float = 0.3) -> sv.Detections:
    """Turn COCO detections into our classes by pairing each bike/board with the person covering most of it."""
    people = det.xyxy[det.class_id == COCO_PERSON]
    riding = np.zeros(len(people), bool)
    boxes, labels = [], []
    for coco_id, label in ((COCO_BICYCLE, CYCLIST), (COCO_SKATEBOARD, SCOOTER)):
        for v in det.xyxy[det.class_id == coco_id]:
            if not len(people):
                break
            cover = np.where(riding, 0, covered(people, v))
            i = cover.argmax()
            if cover[i] < min_cover:
                continue
            riding[i] = True
            p = people[i]
            boxes.append(
                [min(p[0], v[0]), min(p[1], v[1]), max(p[2], v[2]), max(p[3], v[3])]
            )
            labels.append(label)
    boxes += list(people[~riding])
    labels += [PEDESTRIAN] * int((~riding).sum())
    cars = det.xyxy[np.isin(det.class_id, COCO_VEHICLES)]
    boxes += list(cars)
    labels += [CAR] * len(cars)
    return sv.Detections(
        xyxy=np.array(boxes, float).reshape(-1, 4), class_id=np.array(labels, int)
    )


def build(every_s: float, threshold: float, scan_s: float = 0.5) -> None:
    """Scan clips every `scan_s`; keep every frame with a cyclist/scooter, other frames only every `every_s`."""
    from rfdetr import RFDETRMedium

    model = RFDETRMedium()
    shutil.rmtree(DATASET, ignore_errors=True)
    valid_clips = set(
        CLIPS[::5]
    )  # split by clip, so near-duplicate frames never straddle train/valid
    splits = {"train": {}, "valid": {}}
    keep_every = max(1, round(every_s / scan_s))
    for clip in CLIPS:
        split = splits["valid" if clip in valid_clips else "train"]
        out = DATASET / ("valid" if clip in valid_clips else "train")
        out.mkdir(parents=True, exist_ok=True)
        stride = round(sv.VideoInfo.from_video_path(str(clip)).fps * scan_s)
        for n, frame in enumerate(
            sv.get_video_frames_generator(str(clip), stride=stride)
        ):
            det = to_riders(model.predict(frame[..., ::-1].copy(), threshold=threshold))
            if n % keep_every and not np.isin(det.class_id, [CYCLIST, SCOOTER]).any():
                continue
            path = str(out / f"{clip.stem}_{n:03d}.jpg")
            cv2.imwrite(path, frame)
            split[path] = det
    for name, annotations in splits.items():
        ds = sv.DetectionDataset(
            classes=CLASSES, images=list(annotations), annotations=annotations
        )
        ds.as_coco(annotations_path=str(DATASET / name / "_annotations.coco.json"))
        counts = np.bincount(
            np.concatenate([d.class_id for d in annotations.values()]),
            minlength=len(CLASSES),
        )
        print(
            f"{name}: {len(ds)} frames, "
            + ", ".join(f"{c}={k}" for c, k in zip(CLASSES, counts))
        )


def train(epochs: int, batch_size: int) -> None:
    from rfdetr import RFDETRNano

    RFDETRNano().train(
        dataset_dir=str(DATASET),
        output_dir=str(RUN),
        epochs=epochs,
        batch_size=batch_size,
        grad_accum_steps=max(1, 16 // batch_size),
        num_workers=0,
    )


def preview(threshold: float) -> None:
    from rfdetr import RFDETRNano

    model = RFDETRNano(pretrain_weights=str(RUN / "checkpoint_best_total.pth"))
    out = RUN / "preview"
    out.mkdir(exist_ok=True)
    box, label = sv.BoxAnnotator(), sv.LabelAnnotator()
    for path in sorted((DATASET / "valid").glob("*.jpg"))[::10]:
        frame = cv2.imread(str(path))
        det = model.predict(frame[..., ::-1].copy(), threshold=threshold)
        names = [f"{CLASSES[c]} {p:.2f}" for c, p in zip(det.class_id, det.confidence)]
        cv2.imwrite(
            str(out / path.name),
            label.annotate(box.annotate(frame.copy(), det), det, names),
        )
    print(f"wrote previews to {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("step", choices=["build", "train", "preview"])
    ap.add_argument(
        "--every-s",
        type=float,
        default=2.0,
        help="build: seconds between frames without riders (rider frames: every 0.5 s)",
    )
    ap.add_argument("--threshold", type=float, default=0.5)
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--batch-size", type=int, default=4)
    a = ap.parse_args()
    {
        "build": lambda: build(a.every_s, a.threshold),
        "train": lambda: train(a.epochs, a.batch_size),
        "preview": lambda: preview(a.threshold),
    }[a.step]()
