"""Check chapter navigation in a classic motion comic against the authored cuts."""
import json
from pathlib import Path
import subprocess


def verify_scenes(movie, expected, fps):
    """Check a sequence of (start_ms, end_ms, title) triples with a frame of tolerance."""
    chapters = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_chapters", "-of", "json", str(Path(movie).resolve())
    ]))["chapters"]
    return compare_scenes(chapters, expected, fps)


def compare_scenes(chapters, expected, fps):
    if not expected or len(chapters) != len(expected) or fps <= 0:
        raise ValueError("Invalid scene count or frame rate")
    worst = 0
    last = 0
    for i, (actual, (a, b, label)) in enumerate(zip(chapters, expected), 1):
        if a != last or b <= a:
            raise ValueError(f"Non-contiguous scene {i}")
        last = b
        if not label or actual.get("tags", {}).get("title") != label:
            raise ValueError(f"Scene title mismatch at {i}")
        start = float(actual["start_time"])*1000
        stop = float(actual["end_time"])*1000
        delta = max(abs(start-a), abs(stop-b))
        if not (0 <= start < stop and delta <= 1000/fps + 1e-3):
            raise ValueError(f"Scene boundary mismatch at {i}")
        worst = max(worst, delta)
    return worst
