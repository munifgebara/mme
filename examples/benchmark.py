"""Run from the repository root with python -m examples.benchmark."""
import argparse
import io
import json
import tempfile
import time
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path

from mme.comic import Panel
from mme.render import render, select_encoder
from mme.sync import read_srt, verify_mp4, write_srt
from mme.timeline import load


def excerpt(timeline, count, folder):
    """Keep the original frame boundaries and clip shifted cues to the last frame."""
    if count is None:
        return timeline
    if not 1 <= count <= len(timeline.shots):
        raise ValueError(f"--shots must be between 1 and {len(timeline.shots)}")
    clip = replace(timeline, shots=timeline.shots[:count])
    if not clip.subtitles:
        return clip
    limit = clip.frames * 1000 // clip.fps
    cues = [(a, min(b, limit), text)
            for a, b, text in read_srt(clip.subtitles, clip.subtitle_offset_ms) if a < limit]
    path = folder / "excerpt.srt" if cues else None
    if cues:
        write_srt(path, cues)
    return replace(clip, subtitles=path, subtitle_offset_ms=0)


def revision(timeline, folder):
    index = (len(timeline.shots) - 1) // 2
    shot = timeline.shots[index]
    panel = Panel(round(shot.frames * 1000 / timeline.fps))
    panel.caption(0, panel.duration, "REVIEW")
    overlay = folder / "revision.ass"
    if shot.overlay:
        original = shot.overlay.read_text(encoding="utf-8-sig")
        overlay.write_text(original + "\n" + "\n".join(panel.events) + "\n", encoding="utf-8")
    else:
        panel.save(overlay)
    shots = list(timeline.shots)
    shots[index] = replace(shot, overlay=overlay)
    return replace(timeline, shots=tuple(shots)), index + 1


def measure(timeline, folder, encoder, preview, *, reuse=False):
    """Use one empty temporary folder per encoder and resolution."""
    cache = folder / ".mme-cache"
    phases = [("cold", timeline, None)]
    if reuse:
        edited, number = revision(timeline, folder)
        phases.extend([("warm", timeline, None), ("edit", edited, number)])
    for phase, script, number in phases:
        target = folder / f"{phase}.mp4"
        before = set(cache.glob("*.mp4"))
        peaks = []
        with redirect_stdout(io.StringIO()):
            started = time.perf_counter()
            render(script, target, jobs=1, preview=preview, encoder=encoder, peaks=peaks)
            elapsed = time.perf_counter() - started
        added = len(set(cache.glob("*.mp4")) - before)
        if phase != "cold" and added != int(phase == "edit"):
            raise RuntimeError(f"Unexpected cache result for {phase}: {added} new segments")
        yield dict(encoder=encoder, preview=preview, height=360 if preview else script.height,
                   phase=phase, seconds=round(elapsed, 3), peak_ffmpeg_kib=max(peaks, default=None),
                   bytes=target.stat().st_size, frames=script.frames, shots=len(script.shots),
                   edited_shot=number, new_segments=added, drift_ms=verify_mp4(target, script))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("script", type=Path, nargs="?", default=Path(__file__).with_name("demo.json"))
    parser.add_argument("--shots", type=int, help="Use the first N shots")
    parser.add_argument("--cache", action="store_true", help="Also measure reuse and a one-shot edit")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        try:
            timeline = excerpt(load(args.script), args.shots, root)
        except ValueError as exc:
            parser.error(str(exc))
        encoders = ["libx264"]
        if select_encoder("auto") == "h264_nvenc":
            encoders.append("h264_nvenc")
        for encoder in encoders:
            for preview in (True, False):
                folder = root / f"{encoder}-{preview}"
                folder.mkdir()
                for row in measure(timeline, folder, encoder, preview, reuse=args.cache):
                    print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
