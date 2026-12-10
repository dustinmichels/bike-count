"""Paths, sample clips, count lines and pipeline settings."""

import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GATES = ROOT / "data/gates"
CLIPS = [
    *sorted(ROOT.glob("vid_samples/train/*.mp4")),
    *sorted(ROOT.glob("vid_samples/test/*.mp4")),
]
# COCO ids from pretrained RF-DETR -> hand-count classes. Bicycles are not counted themselves (parked bikes).
COCO_PERSON, COCO_BICYCLE = 1, 2
VEHICLES = {3: "car", 4: "motorcycle", 6: "bus", 8: "truck"}
CLASSES = ["cyclist", "pedestrian", "car", "motorcycle", "bus", "truck"]
# Default 576 misses distant cyclists (~60 px tall); 1152 finds them at ~4x the run time.
RESOLUTION = 1152
MIN_MOVE = (
    30  # source px; with no lines drawn, a track counts once it has moved this far
)


def gate_file(video: Path) -> Path | None:
    """Clips are cut as <source>_<start>s.mp4; lines are drawn once per source video."""
    p = GATES / (re.sub(r"_\d+s$", "", video.stem) + ".json")
    return p if p.exists() else None


def load_lines(gates: Path | None) -> list[tuple[str, list]]:
    """(name, [start, end]) per count line drawn in the hand-count app; [] if none."""
    if not gates:
        return []
    return [
        (g["name"] or f"Line {i + 1}", g["line"])
        for i, g in enumerate(json.loads(gates.read_text())["gates"])
    ]


def find_clip(arg: str) -> Path:
    if Path(arg).exists():
        return Path(arg)
    if arg == "random":
        return random.choice(CLIPS)
    if arg.isdigit():
        matches = CLIPS[int(arg) : int(arg) + 1]
    else:
        matches = [c for c in CLIPS if arg in str(c.relative_to(ROOT))]
    if len(matches) != 1:
        sys.exit(
            f"need exactly one clip matching {arg!r}, got: {[c.name for c in matches] or 'none'}"
        )
    return matches[0]
