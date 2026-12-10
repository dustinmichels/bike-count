import sys

from bike_count.app import app
from bike_count.config import CLIPS, ROOT, find_clip, gate_file
from bike_count.track import count


def main():
    show = "--show" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--show"]
    if not args and show:
        for i, c in enumerate(CLIPS):
            print(i, c.relative_to(ROOT))
    elif not args:
        app()

    for arg in args:
        v = find_clip(arg)
        g = gate_file(v)
        print(v, "" if g else "(no roads drawn: counting the whole frame)")
        summary, turns, _ = count(v, g, show=show)
        print(summary.to_string(index=False))
        print(turns.to_string(index=False))


if __name__ == "__main__":
    main()
