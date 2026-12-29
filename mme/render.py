"""Montagem de planos com cache de vídeo, áudio contínuo e legenda opcional."""

import hashlib
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from .timeline import Shot, Timeline


def _run(args: list[str], cwd: Path) -> None:
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *args], cwd=cwd, check=True)


def _filters(shot: Shot, fps: int) -> str:
    if shot.image.suffix.lower() == ".mp4":
        if (shot.zoom_start, shot.zoom_end) != (1, 1):
            raise ValueError("O zoom é aplicado somente a imagens")
        chain = f"fps={fps},scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720"
        chain += f",tpad=stop_mode=clone:stop={shot.frames}"
    else:
        x, y = shot.focus
        steps = max(1, round((shot.frames - 1) * 0.83))
        z = f"{shot.zoom_start:.9f}+({shot.zoom_end-shot.zoom_start:.9f})*(1-cos(PI*min(on/{steps},1)))/2"
        chain = (
            "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,"
            "format=yuv444p,"
            f"zoompan=z='{z}':x='iw*{x:.8f}-iw/zoom/2':y='ih*{y:.8f}-ih/zoom/2':"
            f"d={shot.frames}:s=1280x720:fps={fps},eq=contrast=1.07:saturation=1.15"
        )
    chain += ",setsar=1,format=yuv420p"
    if shot.overlay:
        chain += ",ass=overlay.ass"
    return chain


def _segment(shot: Shot, fps: int, cache: Path) -> Path:
    options = [
        "-an", "-frames:v", str(shot.frames), "-vf", _filters(shot, fps), "-c:v", "libx264",
        "-threads", "3", "-preset", "veryfast", "-crf", "20", "-bf", "0",
        "-pix_fmt", "yuv420p", "-video_track_timescale", str(fps * 1000),
    ]
    signature = hashlib.sha256(repr(options).encode())
    for source in (shot.image, shot.overlay):
        if source:
            with source.open("rb") as stream:
                signature.update(hashlib.file_digest(stream, "sha256").digest())
    dest = cache / (signature.hexdigest() + ".mp4")
    if dest.exists():
        return dest
    with TemporaryDirectory(dir=cache) as tmp:
        folder = Path(tmp)
        if shot.overlay:
            shutil.copyfile(shot.overlay, folder / "overlay.ass")
        _run(["-filter_threads", "1", "-i", str(shot.image), *options, "segment.mp4"], folder)
        (folder / "segment.mp4").replace(dest)
    return dest


def render(timeline: Timeline, output: Path, jobs: int = 2) -> None:
    output = output.resolve()
    if output.suffix.lower() != ".mp4":
        raise ValueError("A saída deve ser MP4")
    if output.exists():
        raise FileExistsError(f"Saída já existente: {output}")
    if not shutil.which("ffmpeg"):
        raise RuntimeError("Instale o FFmpeg com libx264 e libass no PATH")
    cache = output.parent / ".mme-cache"
    cache.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        parts = []
        for i, part in enumerate(pool.map(lambda shot: _segment(shot, timeline.fps, cache), timeline.shots)):
            parts.append(part)
            print(f"Plano {i+1}/{len(timeline.shots)}", flush=True)

    # A montagem final copia os planos e só codifica o áudio e as legendas.
    with TemporaryDirectory(dir=cache) as tmp:
        folder = Path(tmp)
        playlist = folder / "sequence.txt"
        playlist.write_text("".join(f"file '../{p.name}'\n" for p in parts), encoding="ascii")
        inputs = ["-f", "concat", "-safe", "0", "-i", "sequence.txt"]
        maps = ["-map", "0:v:0", "-c:v", "copy"]
        if timeline.audio:
            inputs += ["-i", str(timeline.audio)]
            maps += ["-map", "1:a:0", "-af", "apad", "-c:a", "aac", "-b:a", "128k"]
        if timeline.subtitles:
            inputs += ["-i", str(timeline.subtitles)]
            index = 2 if timeline.audio else 1
            maps += ["-map", f"{index}:s:0", "-c:s", "mov_text", "-metadata:s:s:0",
                     "language=por", "-disposition:s:0", "0"]
        duration = timeline.frames / timeline.fps
        _run([*inputs, *maps, "-t", f"{duration:.8f}", "-movflags", "+faststart", str(output)], folder)
