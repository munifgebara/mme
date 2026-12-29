"""Measure and balance isolated mono dialogue before mixing effects."""
import math
import re
import subprocess
import sys
import wave
from array import array
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Line:
    start_ms: int
    end_ms: int
    speaker: str
    scene: str
    emotion: str = "neutral"
    gain_db: float = 0


def measure(path: Path, line: Line | None = None) -> dict:
    """EBU R128 integrated loudness and oversampled true peak, including encoded files."""
    args = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats"]
    if line:
        if not 0 <= line.start_ms < line.end_ms:
            raise ValueError("Invalid line timing")
        args += ["-ss", str(line.start_ms / 1000), "-t", str((line.end_ms-line.start_ms) / 1000)]
    log = subprocess.run([*args, "-i", str(path.resolve()), "-map", "0:a:0",
                          "-af", "ebur128=peak=true:framelog=verbose", "-f", "null", "-"],
                         stderr=subprocess.PIPE, check=True).stderr
    def value(pattern):
        matches = re.findall(pattern, log)
        if not matches:
            raise RuntimeError("Missing EBU R128 summary")
        number = float(matches[-1])
        return number if math.isfinite(number) else None

    lufs = value(rb"I:\s*(\S+) LUFS")
    peak = value(rb"Peak:\s*(\S+) dBFS")
    result = dict(lufs=lufs, true_peak_db=peak, unreliable=lufs is None or lufs <= -70 or peak is None)
    if line:
        result.update(vars(line))
        result["unreliable"] |= line.end_ms - line.start_ms < 400
    return result


def check_mix(path: Path) -> dict:
    report = measure(path)
    if report["true_peak_db"] is None or report["true_peak_db"] >= 0:
        raise ValueError("Silent or clipping mix")
    return report


def balance(source: Path, output: Path, lines: list[Line], speakers: dict[str, float],
            emotions: dict[str, float] | None = None, ramp_ms: int = 12) -> None:
    """Apply relative gain only inside annotated lines. Gaps remain bit-exact."""
    if ramp_ms <= 0:
        raise ValueError("Positive ramp required")
    with wave.open(str(source), "rb") as wav:
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
            raise ValueError("Expected mono PCM16 dialogue")
        rate = wav.getframerate()
        samples = array("h", wav.readframes(wav.getnframes()))
    if sys.byteorder != "little":
        samples.byteswap()
    previous = 0
    ramp = max(1, round(rate * ramp_ms / 1000))
    for line in lines:
        start, end = (round(t * rate / 1000) for t in (line.start_ms, line.end_ms))
        if not previous <= start < end <= len(samples):
            raise ValueError("Overlapping, unsorted or out-of-range speech")
        previous = end
        db = speakers.get(line.speaker, 0) + (emotions or {}).get(line.emotion, 0) + line.gain_db
        if not -90 <= db <= 24:
            raise ValueError("Invalid gain")
        if not db:
            continue
        change = 10 ** (db / 20) - 1
        for i in range(start, end):
            fraction = min(ramp, i-start, end-1-i) / ramp
            sample = round(samples[i] * (1 + fraction * change))
            if abs(sample) >= 32767:
                raise ValueError(f"Clipping in {line.scene} at {line.start_ms} ms")
            samples[i] = sample
    if sys.byteorder != "little":
        samples.byteswap()
    with output.open("xb") as stream, wave.open(stream, "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "NONE"))
        wav.writeframes(samples.tobytes())
