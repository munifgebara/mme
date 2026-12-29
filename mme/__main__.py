import argparse
import subprocess
from pathlib import Path

from .render import render
from .timeline import load


def main() -> None:
    parser = argparse.ArgumentParser(description="Monlevade Motion Engine")
    parser.add_argument("script", type=Path, help="roteiro JSON")
    parser.add_argument("-o", "--output", type=Path, help="produzir MP4 após validar")
    parser.add_argument("-j", "--jobs", type=int, default=2, choices=range(1, 9))
    args = parser.parse_args()
    try:
        timeline = load(args.script)
        print(f"{len(timeline.shots)} planos | {timeline.frames} quadros | "
              f"{timeline.frames / timeline.fps:.3f} s")
        if args.output:
            render(timeline, args.output, args.jobs)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
