"""Marcas de narração, mixagem de faixas alinhadas e conferência do MP4."""

import json
import math
import re
import subprocess
import unicodedata
from pathlib import Path
from tempfile import TemporaryDirectory

_STAMP = r"(\d{2,}):([0-5]\d):([0-5]\d),(\d{3})"


def _ms(hours, minutes, seconds, millis):
    return ((int(hours)*60 + int(minutes))*60 + int(seconds))*1000 + int(millis)


def read_srt(path: Path, offset_ms: int = 0) -> list[tuple[int, int, str]]:
    """SRT UTF-8 de voz única, com correção global em milissegundos."""
    if type(offset_ms) is not int:
        raise ValueError("O deslocamento deve ser inteiro")
    raw = path.read_text(encoding="utf-8-sig").strip()
    cues = []
    for i, block in enumerate(re.split(r"\n[ \t]*\n+", raw), 1):
        lines = block.splitlines()
        if lines and lines[0].strip().isdigit():
            lines.pop(0)
        match = re.fullmatch(_STAMP + r"\s*-->\s*" + _STAMP, lines[0].strip()) if lines else None
        if not match or len(lines) < 2:
            raise ValueError(f"SRT {i} com tempo inválido ou sem texto")
        start = _ms(*match.groups()[:4]) + offset_ms
        end = _ms(*match.groups()[4:]) + offset_ms
        if start < 0 or end <= start or (cues and start < cues[-1][1]):
            raise ValueError(f"SRT {i} com intervalo inválido ou sobreposto")
        cues.append((start, end, "\n".join(lines[1:])))
    return cues


def write_srt(path: Path, cues: list[tuple[int, int, str]]) -> None:
    def stamp(ms):
        seconds, fraction = divmod(ms, 1000)
        return f"{seconds//3600:02}:{seconds//60%60:02}:{seconds%60:02},{fraction:03}"

    path.write_text("".join(f"{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n\n"
                            for i, (a, b, text) in enumerate(cues, 1)), encoding="utf-8")


def mix_audio(tracks: list[tuple[Path, float]], output: Path) -> float:
    """Voz primeiro. Ganhos em dB. Mede o pico antes de quantizar para PCM16."""
    if not tracks or output.suffix.lower() != ".wav":
        raise ValueError("Informe faixas e uma saída WAV")
    args = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-n"]
    filters = []
    pads = ""
    for i, (path, gain) in enumerate(tracks):
        if type(gain) not in (int, float) or not math.isfinite(gain) or not -120 <= gain <= 60:
            raise ValueError("Ganho inválido")
        args += ["-i", str(path.resolve())]
        filters.append(f"[{i}:a:0]aresample=48000,volume={gain}dB[a{i}]")
        pads += f"[a{i}]"
    filters.append(f"{pads}amix=inputs={len(tracks)}:duration=first:normalize=0,"
                   "aformat=sample_fmts=flt,astats=reset=0[out]")
    with TemporaryDirectory() as tmp:
        mix = Path(tmp) / "mix.wav"
        run = subprocess.run([*args, "-filter_complex", ";".join(filters), "-map", "[out]",
                              "-c:a", "pcm_f32le", str(mix)], stderr=subprocess.PIPE)
        if run.returncode:
            raise RuntimeError(run.stderr.decode(errors="replace")[-800:])
        peaks = re.findall(rb"Peak level dB:\s*(\S+)", run.stderr)
        if not peaks:
            raise RuntimeError("FFmpeg não informou o pico")
        peak = float(peaks[-1])
        if math.isnan(peak) or peak >= 0:
            raise ValueError(f"Risco de saturação ({peak:.2f} dBFS). Reduza os ganhos.")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-n", "-i", str(mix),
                        "-c:a", "pcm_s16le", str(output.resolve())], check=True)
    return peak


def check_caption_text(expected, actual):
    """Compare visible words without depending on line wraps or Unicode composition."""
    if len(expected) != len(actual):
        raise ValueError("Subtitle count mismatch")
    for i, (src, dst) in enumerate(zip(expected, actual), 1):
        if unicodedata.normalize("NFC", src[2]).split() != unicodedata.normalize("NFC", dst[2]).split():
            raise ValueError(f"Subtitle text mismatch at cue {i}")


def verify_caption_text(movie, source):
    with TemporaryDirectory() as tmp:
        extracted = Path(tmp)/"captions.srt"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(Path(movie).resolve()),
                        "-map", "0:s:0", "-f", "srt", str(extracted)], check=True)
        check_caption_text(read_srt(Path(source)), read_srt(extracted))


def decode_check(path: Path, *, audio=True) -> None:
    """Decode all expected media streams, failing on a corrupt packet or missing track."""
    maps = ["-map", "0:v:0"]
    if audio:
        maps += ["-map", "0:a:0"]
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "2",
                    "-i", str(Path(path).resolve()), *maps, "-f", "null", "-"], check=True)


def verify_mp4(path: Path, timeline) -> float:
    """Confere cada quadro e legenda e os limites do áudio. Retorna erro máximo em ms."""
    def probe(*args):
        return json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", *args, "-of", "json", str(path.resolve())
        ]))

    streams = probe("-show_streams")["streams"]
    duration = timeline.frames / timeline.fps
    errors = []

    def track(kind):
        for stream in streams:
            if stream["codec_type"] == kind:
                return stream
        raise ValueError(f"Faixa ausente no MP4: {kind}")

    def packets(selector):
        return probe("-select_streams", selector, "-show_packets",
                     "-show_entries", "packet=pts_time,duration_time,size")["packets"]

    def bounds(stream):
        start = float(stream["start_time"])
        errors.extend([abs(start), abs(start + float(stream["duration"]) - duration)])

    bounds(track("video"))
    video = packets("v:0")
    if len(video) != timeline.frames:
        raise ValueError(f"Esperados {timeline.frames} quadros, encontrados {len(video)}")
    for i, pts in enumerate(sorted(float(p["pts_time"]) for p in video)):
        errors.append(abs(pts - i/timeline.fps))
    if timeline.audio:
        bounds(track("audio"))
    if timeline.subtitles:
        sub = track("subtitle")
        if sub["codec_name"] != "mov_text" or sub.get("tags", {}).get("language") != "por":
            raise ValueError("Esperava legenda mov_text em português")
        cues = read_srt(timeline.subtitles, timeline.subtitle_offset_ms)
        # O MP4 usa amostras de dois bytes para limpar a legenda entre falas.
        actual = [p for p in packets("s:0") if int(p["size"]) > 2]
        if len(actual) != len(cues):
            raise ValueError(f"Esperadas {len(cues)} legendas, encontradas {len(actual)}")
        for (start, end, _), packet in zip(cues, actual):
            pts = float(packet["pts_time"])
            errors.extend([abs(pts - start/1000),
                           abs(pts + float(packet["duration_time"]) - end/1000)])
    worst = max(errors)
    if worst > 1/timeline.fps + 1e-6:
        raise ValueError(f"Desvio de {worst*1000:.3f} ms ultrapassa um quadro")
    return worst*1000
