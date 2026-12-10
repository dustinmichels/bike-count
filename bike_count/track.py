"""Detection (RF-DETR), tracking (ByteTrack) and per-line counting."""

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
    MIN_MOVE,
    RESOLUTION,
    VEHICLES,
    load_lines,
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
    draw_lines=True,
    tracks_only=False,
):
    """Return (counts per line x class, from->to counts x class, one row per counted track)
    and optionally write an annotated video. `tracks_only` draws every moving track's
    whole path, coloured by class, on black instead of the video."""
    global _model
    if _model is None:
        from rfdetr import RFDETRMedium

        _model = RFDETRMedium(resolution=RESOLUTION)

    lines = load_lines(gates)
    crossed: dict[int, dict[str, float]] = defaultdict(
        dict
    )  # track id -> line -> first time

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"cannot open {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w, h = (
        int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
    )
    # Bottom centre = where the object touches the road. Either direction counts.
    zones = [
        (
            name,
            sv.LineZone(
                start=sv.Point(*a),
                end=sv.Point(*b),
                triggering_anchors=[sv.Position.BOTTOM_CENTER],
            ),
        )
        for name, (a, b) in lines
    ]
    # Distant riders score 0.35-0.6; the default 0.7 never starts their tracks.
    tracker = ByteTrackTracker(frame_rate=fps, track_activation_threshold=0.4)
    panel_w = 360  # running-count panel to the right of the video
    writer = raw = None
    if out_video:
        raw = Path(tempfile.mkdtemp()) / "raw.mp4"
        writer = cv2.VideoWriter(
            str(raw), cv2.VideoWriter.fourcc(*"mp4v"), fps, (w + panel_w, h)
        )
    boxes, labels = sv.BoxAnnotator(), sv.LabelAnnotator()
    trace = sv.TraceAnnotator(trace_length=int(fps * 2))
    zone_ann = [
        (zone, sv.LineZoneAnnotator(color=c, text_scale=0.6))
        for (_, zone), c in zip(zones, sv.ColorPalette.DEFAULT.colors * len(zones))
    ]
    names = {COCO_PERSON: "person", **VEHICLES}

    coco_cls: dict[int, int] = {}  # track id -> last COCO class
    riding = defaultdict(lambda: [0, 0])  # track id -> [frames on a bike, frames seen]
    paths = np.zeros((h, w, 3), np.uint8)  # tracks_only canvas; trails accumulate
    last: dict[int, tuple[int, int]] = {}  # track id -> last drawn point
    # BGR per class for tracks_only; classes not listed draw grey.
    colors = {
        "cyclist": (0, 200, 255),
        "pedestrian": (80, 255, 80),
        "car": (255, 140, 60),
    }
    start: dict[int, np.ndarray] = {}  # track id -> first bottom-centre point

    def label(tid):
        c = coco_cls[tid]
        if c != COCO_PERSON:
            return VEHICLES[c]
        on, seen = riding[tid]
        return "cyclist" if on * 2 >= seen else "pedestrian"

    def hits(tid):
        """(time, line) for each line this track crossed, oldest first."""
        return sorted((t, name) for name, t in crossed[tid].items())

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
        moving = np.array(
            [
                np.hypot(*(p - start.setdefault(t, p))) >= MIN_MOVE
                for t, p in zip(det.tracker_id, feet)
            ],
            bool,
        )
        now = round(i / fps, 2)
        for name, zone in zones:
            cin, cout = zone.trigger(det)
            for tid in det.tracker_id[cin | cout]:
                crossed[tid].setdefault(name, now)
        if (
            not zones
        ):  # no lines drawn: count everything that moves anywhere in the frame
            for tid in det.tracker_id[moving]:
                crossed[tid].setdefault("frame", now)

        if writer or show:
            # Parked cars and people standing still: no box, label or trace.
            det, on_bike = _sel(det, moving), on_bike[moving]
            assert det.tracker_id is not None and det.class_id is not None
            assert det.confidence is not None
            tags = [
                f"#{t} {'cyclist' if r else names[c]} {p:.2f}"
                for t, c, r, p in zip(
                    det.tracker_id, det.class_id, on_bike, det.confidence
                )
            ]
            if tracks_only:
                for t, p in zip(det.tracker_id, feet[moving]):
                    p = (int(p[0]), int(p[1]))  # cv2 rejects numpy ints
                    a = last.get(t, (int(start[t][0]), int(start[t][1])))
                    c = colors.get(label(t), (160, 160, 160))
                    cv2.line(paths, a, p, c, 2, cv2.LINE_AA)
                    last[t] = p
                img = paths.copy()
            else:
                img = trace.annotate(
                    boxes.annotate(np.array(frame, np.uint8), det), det
                )
                img = labels.annotate(img, det, labels=tags)
            for zone, ann in zone_ann if draw_lines and not tracks_only else []:
                img = ann.annotate(img, zone)
            tally = defaultdict(int)
            for t in crossed:
                tally[label(t)] += 1
            stats = [
                ("time", f"{i / fps:.1f} s"),
                ("", ""),
                ("COUNTED", ""),
                *((c, str(tally[c])) for c in CLASSES),
                ("", ""),
                ("moving now", str(len(det))),
            ]
            panel = np.zeros((h, panel_w, 3), np.uint8)
            font, white = cv2.FONT_HERSHEY_SIMPLEX, (255, 255, 255)
            for k, (name, val) in enumerate(stats):
                y = 40 + 34 * k
                col = colors.get(name, white) if tracks_only else white  # legend
                cv2.putText(panel, name, (16, y), font, 0.8, col, 2, cv2.LINE_AA)
                (tw, _), _ = cv2.getTextSize(val, font, 0.8, 2)
                x = panel_w - 24 - tw  # right-align numbers
                cv2.putText(panel, val, (x, y), font, 0.8, col, 2, cv2.LINE_AA)
            img = np.hstack([img, panel])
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

    rows = []
    for tid in crossed:
        hit = hits(tid)
        rows.append(
            {
                "track": int(tid),
                "cls": label(tid),
                "from": hit[0][1],
                "to": hit[-1][1],
                "lines": [n for _, n in hit],
                "t": hit[0][0],
            }
        )
    ev = pd.DataFrame(rows, columns=["track", "cls", "from", "to", "lines", "t"])
    # A track that turns counts on both of its lines.
    on_line = ev.explode("lines")
    summary = (
        pd.crosstab(on_line.lines, on_line.cls)
        .reindex([n for n, _ in lines] or ["frame"], columns=CLASSES, fill_value=0)
        .rename_axis("line")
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
    return summary, turns, ev.assign(lines=ev.lines.str.join(" → "))
