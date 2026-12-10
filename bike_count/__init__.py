"""Count cyclists, pedestrians and vehicles on the road polygons drawn in the hand-count app.

  uv run bike-count              # web app at http://localhost:7860: upload a clip, get counts
  uv run bike-count CLIP         # print counts for one clip
  uv run bike-count --show CLIP  # also watch detections, tracks and roads live (q quits)
  uv run bike-count --show       # list the sample clips

CLIP is a path, or a sample clip in vid_samples/: its index from the list, any unique part of its name, or random.

Pipeline: RF-DETR Medium (COCO) -> ByteTrack -> sv.PolygonZone per road in data/gates/<source>.json.
A track counts on a road if its bottom centre is inside for MIN_FRAMES and moves MIN_MOVE px there
(parked cars don't). Its first and last roads, by time, give where it came from and went to.
A tracked person is a cyclist if a bicycle box sits mostly inside theirs in at least half their frames.

Modules: config (paths, clips, roads, thresholds), track (detection, tracking, counting), app (web UI).
"""
