"""Count cyclists, pedestrians and vehicles crossing the count lines drawn in the hand-count app.

  uv run bike-count              # web app at http://localhost:7860: upload a clip, get counts
  uv run bike-count CLIP         # print counts for one clip
  uv run bike-count --show CLIP  # also watch detections, tracks and lines live (q quits)
  uv run bike-count --show       # list the sample clips

CLIP is a path, or a sample clip in vid_samples/: its index from the list, any unique part of its name, or random.

Pipeline: RF-DETR Medium (COCO) -> ByteTrack -> sv.LineZone per line in data/gates/<source>.json.
A track counts on a line once its bottom centre crosses it, in either direction, once per line.
Its first and last lines, by time, give where it came from and went to. With no lines drawn,
every track that moves MIN_MOVE px counts (parked cars don't).
A tracked person is a cyclist if a bicycle box sits mostly inside theirs in at least half their frames.

Modules: config (paths, clips, lines, thresholds), track (detection, tracking, counting), app (web UI).
"""
