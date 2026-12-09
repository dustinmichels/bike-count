import cv2
import numpy as np
import pandas as pd

from bikecount.count import riding
from bikecount.roads import Editor, direction_groups, road_of


def test_direction_groups_wraps_and_ignores_travel_direction():
    labels = direction_groups(np.array([0, 1, 178, -179, 33, 213]))
    assert len(set(labels[:4])) == 1  # 0, 1, 178, -179 are all "horizontal"
    assert (
        labels[4] == labels[5] != labels[0]
    )  # 33 and 213 are the same road, opposite ways
    assert direction_groups(np.array([45.0])).tolist() == [0]


def test_road_of_picks_road_holding_most_points():
    roads = [
        {"name": "a", "points": [[0, 0], [10, 0], [10, 10], [0, 10]]},
        {"name": "b", "points": [[5, 0], [30, 0], [30, 10], [5, 10]]},
    ]
    assert road_of(np.array([[2, 5], [20, 5], [25, 5]]), roads) == "b"
    assert road_of(np.array([[50, 50]]), roads) is None


def test_editor_insert_drag_delete_and_new_road(tmp_path):
    roads = [{"name": "r", "points": [[0, 0], [100, 0], [100, 100], [0, 100]]}]
    ed = Editor(tmp_path / "x_0001s.mp4", roads, np.zeros((200, 200, 3), np.uint8))
    ed.on_mouse(
        cv2.EVENT_LBUTTONDOWN, 50, 1, 0
    )  # on top edge -> insert vertex and drag it
    ed.on_mouse(cv2.EVENT_MOUSEMOVE, 50, -20, 0)
    ed.on_mouse(cv2.EVENT_LBUTTONUP, 50, -20, 0)
    assert roads[0]["points"][1] == [50, -20]
    ed.on_mouse(cv2.EVENT_RBUTTONDOWN, 50, -20, 0)
    assert len(roads[0]["points"]) == 4
    ed.key(ord("n"))
    for x, y in [(120, 120), (180, 120), (150, 180)]:
        ed.on_mouse(cv2.EVENT_LBUTTONDOWN, x, y, 0)
    ed.key(13)
    assert len(roads) == 2 and len(roads[1]["points"]) == 3 and not ed.adding
    ed.key(ord("n"))
    ed.key(13)  # fewer than 3 points -> discarded
    assert len(roads) == 2


def test_riding_marks_person_over_bicycle():
    rows = []
    for f in range(4):
        rows.append((f, 1, "person", 10, 0, 30, 60))  # rider above bike
        rows.append((f, 2, "bicycle", 8, 30, 32, 62))
        rows.append((f, 3, "person", 200, 0, 220, 60))  # pedestrian far away
    t = pd.DataFrame(rows, columns=["frame", "track_id", "cls", "x1", "y1", "x2", "y2"])
    assert riding(t) == {1}
