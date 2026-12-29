"""Montagem de planos com cache de vídeo, áudio contínuo e legenda opcional."""

import hashlib
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from .layers import composite
from .timeline import Shot, Timeline
from .sync import read_srt, write_srt


def _run(args: list[str], cwd: Path) -> None:
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *args], cwd=cwd, check=True)


def _background(shot: Shot, fps: int, height: int) -> str:
    size = f"{height*16//9}:{height}"
    if shot.image.suffix.lower() == ".mp4":
        if (shot.zoom_start, shot.zoom_end) != (1, 1):
            raise ValueError("O zoom é aplicado somente a imagens")
        chain = f"fps={fps},scale={size}:force_original_aspect_ratio=increase,crop={size}"
        chain += f",tpad=stop_mode=clone:stop={shot.frames}"
    else:
        x, y = shot.focus
        steps = max(1, round((shot.frames - 1) * 0.83))
        # Coordenadas fracionárias evitam que o centro oscile com o zoom.
        z = f"({shot.zoom_start:.9f}+({shot.zoom_end-shot.zoom_start:.9f})*(1-cos(PI*min((in-1)/{steps},1)))/2)"
        # Um erro de ponto flutuante ao voltar a 1x pode inverter os limites de clip.
        if shot.zoom_start > shot.zoom_end == 1:
            z = f"max(1,{z})"
        left = f"clip({x:.9f}-0.5/{z},0,1-1/{z})"
        top = f"clip({y:.9f}-0.5/{z},0,1-1/{z})"
        right, bottom = f"({left}+1/{z})", f"({top}+1/{z})"
        repeat = f"loop=loop={shot.frames-1}:size=1:start=0,settb=1/{fps},setpts=N,"
        chain = f"scale={size}:force_original_aspect_ratio=increase,crop={size},"
        moving = shot.zoom_start != shot.zoom_end
        if moving:
            chain += repeat
        if moving or shot.zoom_start != 1:
            chain += (
                f"perspective=x0='W*{left}':y0='H*{top}':x1='W*{right}':y1='H*{top}':"
                f"x2='W*{left}':y2='H*{bottom}':x3='W*{right}':y3='H*{bottom}':"
                "eval=frame:interpolation=linear,"
            )
        if not moving:
            chain += repeat
        chain += "eq=contrast=1.07:saturation=1.15"
    return chain + ",setsar=1"


def _filters(shot: Shot, fps: int, height: int = 720) -> str:
    base = _background(shot, fps, height)
    chain = "format=yuv420p"
    if shot.overlay:
        chain += ",ass=overlay.ass"
    if shot.layers:
        return composite(shot.layers, shot.camera, fps, shot.frames, height, base, chain)
    return base + "," + chain


def _segment(shot: Shot, fps: int, cache: Path, height: int = 720) -> Path:
    graph = _filters(shot, fps, height)
    filters = (["-/filter_complex", "layers.txt", "-map", "[out]"]
               if shot.layers else ["-vf", graph])
    options = [
        "-r", str(fps), "-an", "-frames:v", str(shot.frames), *filters, "-c:v", "libx264",
        "-threads", "3", "-preset", "veryfast", "-crf", "20", "-bf", "0",
        "-pix_fmt", "yuv420p", "-video_track_timescale", str(fps * 1000),
    ]
    signature = hashlib.sha256(repr(options).encode())
    if shot.layers:
        signature.update(graph.encode())
    for source in (shot.image, shot.overlay, *(layer.image for layer in shot.layers)):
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
        inputs = ["-filter_threads", "1", "-i", str(shot.image)]
        if shot.layers:
            (folder / "layers.txt").write_text(graph, encoding="ascii")
            inputs += ["-filter_complex_threads", "1"]
            for layer in shot.layers:
                inputs += ["-framerate", str(fps), "-i", str(layer.image)]
        _run([*inputs, *options, "segment.mp4"], folder)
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
        def segment(shot):
            return _segment(shot, timeline.fps, cache, timeline.height)

        for i, part in enumerate(pool.map(segment, timeline.shots)):
            parts.append(part)
            print(f"Plano {i+1}/{len(timeline.shots)}", flush=True)

    # A montagem final copia os planos e só codifica o áudio e as legendas.
    with TemporaryDirectory(dir=cache) as tmp:
        folder = Path(tmp)
        playlist = folder / "sequence.txt"
        # Durações absolutas em microssegundos evitam acumular o arredondamento
        # em milissegundos de cada contêiner MP4.
        lines = []
        frames = previous_us = 0
        for part, shot in zip(parts, timeline.shots):
            frames += shot.frames
            end_us = round(frames * 1_000_000 / timeline.fps)
            lines.append(f"file '../{part.name}'\nduration {(end_us-previous_us)/1e6:.6f}\n")
            previous_us = end_us
        playlist.write_text("".join(lines), encoding="ascii")
        inputs = ["-f", "concat", "-safe", "0", "-i", "sequence.txt"]
        maps = ["-map", "0:v:0", "-c:v", "copy"]
        if timeline.audio:
            inputs += ["-i", str(timeline.audio)]
            maps += ["-map", "1:a:0", "-af", "apad", "-c:a", "aac", "-b:a", "128k"]
        if timeline.subtitles:
            cues = read_srt(timeline.subtitles, timeline.subtitle_offset_ms)
            write_srt(folder / "captions.srt", cues)
            inputs += ["-i", "captions.srt"]
            index = 2 if timeline.audio else 1
            maps += ["-map", f"{index}:s:0", "-c:s", "mov_text", "-metadata:s:s:0",
                     "language=por", "-disposition:s:0", "0"]
        duration = timeline.frames / timeline.fps
        _run([*inputs, *maps, "-t", f"{duration:.8f}", "-movflags", "+faststart", str(output)], folder)
