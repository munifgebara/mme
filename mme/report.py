"""Print technical metadata without source paths or manuscript excerpts."""
from fractions import Fraction
import json
from pathlib import Path
import subprocess

from .dialogue import check_mix
from .sync import verify_mp4


def technical_report(movie, timeline):
    movie = Path(movie)
    worst = verify_mp4(movie, timeline)
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,codec_name,width,height,avg_frame_rate:chapter=id",
        "-of", "json", str(movie.resolve())
    ]))
    video = next(t for t in info["streams"] if t["codec_type"] == "video")
    return dict(width=video["width"], height=video["height"], codec=video["codec_name"],
                fps=float(Fraction(video["avg_frame_rate"])), frames=timeline.frames,
                shots=len(timeline.shots), scenes=len(info.get("chapters", [])),
                worst_sync_ms=round(worst, 4), size_bytes=movie.stat().st_size,
                mix=check_mix(movie) if timeline.audio else None)
