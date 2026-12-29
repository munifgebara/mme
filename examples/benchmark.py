"""Run from the repository root with python -m examples.benchmark."""
import json
import tempfile
import time
from pathlib import Path

from mme.render import render, select_encoder
from mme.sync import verify_mp4
from mme.timeline import load


def main():
    timeline = load(Path(__file__).with_name("demo.json"))
    encoders = ["libx264"]
    if select_encoder("auto") == "h264_nvenc":
        encoders.append("h264_nvenc")
    else:
        print("NVENC probe failed, skipping GPU measurements.")
    for encoder in encoders:
        for preview in (True, False):
            with tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "demo.mp4"
                peaks = []
                started = time.perf_counter()
                render(timeline, target, jobs=1, preview=preview, encoder=encoder, peaks=peaks)
                elapsed = time.perf_counter() - started
                print(json.dumps(dict(encoder=encoder, preview=preview, seconds=round(elapsed, 3),
                                      peak_ffmpeg_kib=max(peaks, default=None), bytes=target.stat().st_size,
                                      frames=timeline.frames, drift_ms=verify_mp4(target, timeline))))


if __name__ == "__main__":
    main()
