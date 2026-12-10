"""Detection (RF-DETR), tracking (ByteTrack) and per-road counting."""

import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import supervision as sv
from trackers import ByteTrackTracker

from bike_count.config import (
    CLASSES,
    COCO_BICYCLE,
    COCO_PERSON,
    MIN_FRAMES,
    MIN_MOVE,
    RESOLUTION,
    VEHICLES,
    load_roads,
)

_model = None


def covered(boxes: np.ndarray, box: np.ndarray) -> np.ndarray:
    """Fraction of `box` that lies inside each of `boxes` (all xyxy)."""
    w = np.minimum(boxes[:, 2], box[2]) - np.maximum(boxes[:, 0], box[0])
    h = np.minimum(boxes[:, 3], box[3]) - np.maximum(boxes[:, 1], box[1])
    return (
        np.clip(w, 0, None)
        * np.clip(h, 0, None)
        / ((box[2] - box[0]) * (box[3] - box[1]))
    )


def _sel(det: sv.Detections, mask: np.ndarray) -> sv.Detections:
    # Detections[...] is typed as a union (string keys return data fields); a mask returns Detections.
    out = det[mask]
    assert isinstance(out, sv.Detections)
    return out


def count(
    video: Path,
    gates: Path | None,
    out_video: Path | None = None,
    progress=None,
    show=False,
):
    """Return (counts per road x class, from->to counts x class, one row per counted track)
    and optionally write an annotated video."""
    global _model
    if _model is None:
        from rfdetr import RFDETRMedium

        _model = RFDETRMedium(resolution=RESOLUTION)

    roads = load_roads(gates)
    # track id -> road -> [frames inside, first point, last point, first time]
    visits: dict[int, dict[str, list]] = defaultdict(dict)

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"cannot open {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w, h = (
        int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
    )
    # No roads drawn: count everything that moves anywhere in the frame.
    roads = roads or [("frame", [[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])]
    # Bottom centre = where the object touches the road.
    zones = [
        (
            name,
            sv.PolygonZone(
                np.array(poly), triggering_anchors=[sv.Position.BOTTOM_CENTER]
            ),
        )
        for name, poly in roads
    ]
    # Distant riders score 0.35-0.6; the default 0.7 never starts their tracks.
    tracker = ByteTrackTracker(frame_rate=fps, track_activation_threshold=0.4)
    writer = raw = None
    if out_video:
        raw = Path(tempfile.mkdtemp()) / "raw.mp4"
        writer = cv2.VideoWriter(str(raw), cv2.VideoWriter.fourcc(*"mp4v"), fps, (w, h))
    boxes, labels = sv.BoxAnnotator(), sv.LabelAnnotator()
    trace = sv.TraceAnnotator(trace_length=int(fps * 2))
    zone_ann = [
        sv.PolygonZoneAnnotator(zone, color=c, text_scale=0.6)
        for (_, zone), c in zip(zones, sv.ColorPalette.DEFAULT.colors * len(zones))
    ]
    names = {COCO_PERSON: "person", **VEHICLES}

    coco_cls: dict[int, int] = {}  # track id -> last COCO class
    riding = defaultdict(lambda: [0, 0])  # track id -> [frames on a bike, frames seen]
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        # Low threshold: ByteTrack uses low-confidence boxes to keep tracks alive.
        det = _model.predict(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB), threshold=0.3)
        assert isinstance(det, sv.Detections)  # single image + detection model
        assert det.class_id is not None
        bikes = det.xyxy[det.class_id == COCO_BICYCLE]
        det = tracker.update(_sel(det, np.isin(det.class_id, [COCO_PERSON, *VEHICLES])))
        assert det.tracker_id is not None
        det = _sel(det, det.tracker_id >= 0)  # unconfirmed tracks
        # supervision types these fields Optional; tracker output always has them.
        assert det.tracker_id is not None and det.class_id is not None
        assert det.confidence is not None

        people = det.class_id == COCO_PERSON
        on_bike = np.zeros(len(det), bool)
        for b in bikes:
            if people.any():
                cover = np.where(people, covered(det.xyxy, b), 0)
                on_bike[cover.argmax()] |= cover.max() >= 0.3
        for tid, c, r in zip(det.tracker_id, det.class_id, on_bike):
            coco_cls[tid] = c
            if c == COCO_PERSON:
                riding[tid][0] += r
                riding[tid][1] += 1

        feet = det.get_anchors_coordinates(sv.Position.BOTTOM_CENTER)
        for name, zone in zones:
            inside = zone.trigger(det)
            for tid, p in zip(det.tracker_id[inside], feet[inside]):
                v = visits[tid].setdefault(name, [0, p, p, round(i / fps, 2)])
                v[0] += 1
                v[2] = p

        if writer or show:
            tags = [
                f"#{t} {'cyclist' if r else names[c]} {p:.2f}"
                for t, c, r, p in zip(
                    det.tracker_id, det.class_id, on_bike, det.confidence
                )
            ]
            img = trace.annotate(boxes.annotate(np.array(frame, np.uint8), det), det)
            img = labels.annotate(img, det, labels=tags)
            for ann in zone_ann:
                img = ann.annotate(img)
            if writer:
                writer.write(img)
            if show:
                cv2.imshow(video.name, img)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
        i += 1
        if progress and n:
            progress(i / n)
    cap.release()
    if show:
        cv2.destroyAllWindows()

    def label(tid):
        c = coco_cls[tid]
        if c != COCO_PERSON:
            return VEHICLES[c]
        on, seen = riding[tid]
        return "cyclist" if on * 2 >= seen else "pedestrian"

    rows = []
    for tid, seen in visits.items():
        hit = sorted(
            (t, name)
            for name, (k, a, b, t) in seen.items()
            if k >= MIN_FRAMES and np.hypot(*(b - a)) >= MIN_MOVE
        )
        if hit:
            rows.append(
                {
                    "track": int(tid),
                    "cls": label(tid),
                    "from": hit[0][1],
                    "to": hit[-1][1],
                    "roads": [n for _, n in hit],
                    "t": hit[0][0],
                }
            )
    ev = pd.DataFrame(rows, columns=["track", "cls", "from", "to", "roads", "t"])
    # A track that turns counts on both of its roads.
    on_road = ev.explode("roads")
    summary = (
        pd.crosstab(on_road.roads, on_road.cls)
        .reindex([n for n, _ in roads], columns=CLASSES, fill_value=0)
        .rename_axis("road")
        .astype(int)
        .reset_index()
    )
    turns = (
        pd.crosstab([ev["from"], ev.to], ev.cls)
        .reindex(columns=CLASSES, fill_value=0)
        .astype(int)
        .reset_index()
    )

    if writer:
        writer.release()
        assert raw and out_video  # set together with writer
        # Browsers can't play mp4v; re-encode to H.264.
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                raw,
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                out_video,
            ],
            check=True,
        )
    return summary, turns, ev.assign(roads=ev.roads.str.join(" → "))
