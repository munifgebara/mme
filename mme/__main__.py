import argparse
import json
import subprocess
from pathlib import Path

from .render import render
from .timeline import load
from .sync import decode_check, verify_caption_text, verify_mp4


def main() -> None:
    parser = argparse.ArgumentParser(description="Monlevade Motion Engine")
    parser.add_argument("script", type=Path, help="roteiro JSON")
    parser.add_argument("--preview", action="store_true", help="Render 360p without retiming")
    parser.add_argument("--encoder", choices=("auto", "libx264", "h264_nvenc"), default="auto")
    parser.add_argument("-o", "--output", type=Path, help="produzir MP4 após validar")
    parser.add_argument("--verify", type=Path, help="conferir MP4 existente com FFprobe")
    parser.add_argument("--json", action="store_true", help="Print a machine-readable verification report")
    parser.add_argument("--decode", action="store_true", help="Also decode the full video and expected audio")
    parser.add_argument("-j", "--jobs", type=int, default=2, choices=range(1, 9))
    args = parser.parse_args()
    if args.output and args.verify:
        parser.error("Use --verify ou --output separadamente")
    if args.json and not args.verify:
        parser.error("--json requires --verify")
    if args.decode and not args.verify:
        parser.error("--decode requires --verify")
    try:
        timeline = load(args.script)
        if args.decode:
            decode_check(args.verify, audio=timeline.audio is not None)
            if timeline.subtitles:
                verify_caption_text(args.verify, timeline.subtitles)
        if args.json:
            from .report import technical_report
            report = technical_report(args.verify, timeline)
            report["decoded"] = args.decode
            print(json.dumps(report, allow_nan=False))
            return
        print(f"{len(timeline.shots)} planos | {timeline.frames} quadros | "
              f"{timeline.frames / timeline.fps:.3f} s")
        if args.output:
            render(timeline, args.output, args.jobs, encoder=args.encoder, preview=args.preview)
        if args.verify:
            error = verify_mp4(args.verify, timeline)
            print(f"Desvio máximo de tempo no MP4: {error:.4f} ms")
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
