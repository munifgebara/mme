"""Local checks for aligned source audio. No calls to speech providers."""
from math import isfinite
from pathlib import Path
import subprocess

from .aligned import read_aligned


def check_sources(rows, duration, audio_ms, gains, *, require_words=True):
    """Check a chapter before encoding, tolerating MP3 frame padding."""
    if not rows or not isfinite(audio_ms) or abs(audio_ms-duration) > 80:
        raise ValueError("Missing speech or MP3 duration mismatch")
    voices = set()
    for row in rows:
        voice = row["voz"]
        if not voice.strip() or voice not in gains:
            raise ValueError(f"Missing gain for {voice!r}")
        if not -12 <= float(gains[voice]) <= 12:
            raise ValueError(f"Invalid gain for {voice!r}")
        if not row["personagem"].strip() or not row["texto"].strip():
            raise ValueError("Missing speaker or text")
        if require_words and not row.get("words"):
            raise ValueError(f"Missing word alignment for {row['id']}")
        voices.add(voice)
    return dict(blocks=len(rows), voices=len(voices), duration_ms=duration,
                padding_ms=round(audio_ms-duration, 3))


def preflight(audio, alignment, duration, gains, *, require_words=True):
    rows = read_aligned(alignment, duration)
    time = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
        "stream=duration", "-of", "csv=p=0", str(Path(audio).resolve())
    ])
    return check_sources(rows, duration, 1000*float(time), gains, require_words=require_words)
