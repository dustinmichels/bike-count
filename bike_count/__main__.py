import sys

from bike_count.app import app
from bike_count.config import CLIPS, ROOT, find_clip, gate_file
from bike_count.track import count


def main():
    flags = {"--show", "--record", "--no-lines", "--tracks"}
    show = "--show" in sys.argv
    record = "--record" in sys.argv
    args = [a for a in sys.argv[1:] if a not in flags]
    if not args and (show or record):
        for i, c in enumerate(CLIPS):
            print(i, c.relative_to(ROOT))
    elif not args:
        app()

    for arg in args:
        v = find_clip(arg)
        g = gate_file(v)
        print(v, "" if g else "(no lines drawn: counting everything that moves)")
        suffix = "_tracks" if "--tracks" in sys.argv else ""
        out = ROOT / "recordings" / f"{v.stem}{suffix}.mp4" if record else None
        if out:
            out.parent.mkdir(exist_ok=True)
        summary, turns, _ = count(
            v,
            g,
            out_video=out,
            show=show,
            draw_lines="--no-lines" not in sys.argv,
            tracks_only="--tracks" in sys.argv,
        )
        if out:
            print("saved", out)
        print(summary.to_string(index=False))
        print(turns.to_string(index=False))


if __name__ == "__main__":
    main()
