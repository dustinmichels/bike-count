"""Gradio web app: upload a clip, pick its count lines, get counts and an annotated video."""

import tempfile
from pathlib import Path

from bike_count.config import GATES, gate_file
from bike_count.track import count


def app():
    import gradio as gr

    def run(video, gates, progress=gr.Progress()):
        if not video or not gates:
            raise gr.Error("Upload a clip and pick its count lines.")
        out = Path(tempfile.mkdtemp()) / "annotated.mp4"
        summary, turns, ev = count(Path(video), GATES / gates, out, progress)
        return summary, turns, ev, str(out)

    def guess(video):
        g = gate_file(Path(video)) if video else None
        return g.name if g else None

    with gr.Blocks(title="Bike count") as demo:
        with gr.Row():
            with gr.Column():
                video = gr.Video(label="Clip", sources=["upload"])
                gates = gr.Dropdown(
                    sorted(p.name for p in GATES.glob("*.json")),
                    label="Count lines (draw them in the hand-count app)",
                )
                go = gr.Button("Count", variant="primary")
            annotated = gr.Video(label="Detections and count lines")
        summary = gr.Dataframe(
            label="Counts per line (a track that crosses two lines counts on both)"
        )
        turns = gr.Dataframe(label="From -> to")
        events = gr.Dataframe(label="Counted tracks (t = seconds into the clip)")
        video.change(guess, video, gates)
        go.click(run, [video, gates], [summary, turns, events, annotated])
    demo.launch()
