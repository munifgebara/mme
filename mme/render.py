"""Montagem de planos com cache de vídeo, áudio contínuo e legenda opcional."""

import hashlib
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile

from .layers import composite
from .parallax import frames as parallax_frames
from .timeline import Shot, Timeline
from .sync import read_srt, write_srt


def _peaks(log: bytes, peaks) -> None:
    for peak in re.findall(rb"maxrss=(\d+)Ki?B", log):
        peaks.append(int(peak))


def _feed(args: list[str], cwd: Path, frames, peaks=None) -> None:
    """Encode raw frames made by Python. The log goes to a file, so no pipe can fill up."""
    with TemporaryFile() as log:
        command = ["ffmpeg", "-hide_banner", "-nostats", "-benchmark", *args]
        with subprocess.Popen(command, cwd=cwd, stdin=subprocess.PIPE, stderr=log) as process:
            try:
                for frame in frames:
                    process.stdin.write(frame.tobytes())
                process.stdin.close()
            except BrokenPipeError:
                pass
            except BaseException:
                process.kill()
                raise
        log.seek(0)
        text = log.read()
    if process.returncode:
        raise RuntimeError(text.decode(errors="replace")[-800:])
    if peaks is not None:
        _peaks(text, peaks)


def _run(args: list[str], cwd: Path, peaks=None) -> None:
    if peaks is None:
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *args], cwd=cwd, check=True)
        return
    result = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-benchmark", *args],
                            cwd=cwd, stderr=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace")[-800:])
    _peaks(result.stderr, peaks)


def _background(shot: Shot, fps: int, height: int) -> str:
    grade = "eq=contrast=1.07:saturation=1.15"
    if shot.parallax:
        return grade + ",setsar=1"
    size = f"{height*16//9}:{height}"
    if shot.image.suffix.lower() == ".mp4":
        if (shot.zoom_start, shot.zoom_end) != (1, 1):
            raise ValueError("O zoom é aplicado somente a imagens")
        chain = f"fps={fps},scale={size}:force_original_aspect_ratio=increase,crop={size}"
        chain += f",tpad=stop_mode=clone:stop={shot.frames}"
    else:
        # Constant speed until the cut. Easing to a stop made every cut read as a jolt.
        # Coordenadas fracionárias evitam que o centro oscile com o zoom.
        ease = f"min((in-1)/{max(1, shot.frames-1)},1)"
        z = f"({shot.zoom_start:.9f}+({shot.zoom_end-shot.zoom_start:.9f})*{ease})"
        x, y = (f"({a:.9f}+({b-a:.9f})*{ease})" if b != a else f"{a:.9f}"
                for a, b in zip(shot.focus, shot.focus_end or shot.focus))
        # Um erro de ponto flutuante ao voltar a 1x pode inverter os limites de clip.
        if shot.zoom_start > shot.zoom_end == 1:
            z = f"max(1,{z})"
        left = f"clip({x}-0.5/{z},0,1-1/{z})"
        top = f"clip({y}-0.5/{z},0,1-1/{z})"
        right, bottom = f"({left}+1/{z})", f"({top}+1/{z})"
        repeat = f"loop=loop={shot.frames-1}:size=1:start=0,settb=1/{fps},setpts=N,"
        # Zoom into the source detail instead of enlarging an already reduced frame.
        closeup = max(shot.zoom_start, shot.zoom_end) > 1
        moving = closeup and (shot.zoom_start != shot.zoom_end or shot.focus_end is not None)
        # A fixed 2:1 reduction keeps moving frames equally sharp.
        detail = 2 if moving else min(2, shot.zoom_start)
        work = f"{round(height*16/9*detail/2)*2}:{round(height*detail/2)*2}"
        chain = f"scale={work}:force_original_aspect_ratio=increase,crop={work},"
        if moving:
            chain += repeat
        if moving or shot.zoom_start != 1:
            chain += (
                f"perspective=x0='W*{left}':y0='H*{top}':x1='W*{right}':y1='H*{top}':"
                f"x2='W*{left}':y2='H*{bottom}':x3='W*{right}':y3='H*{bottom}':"
                "eval=frame:interpolation=linear,"
                f"scale={size}:flags=area,"
            )
        if not moving:
            chain += repeat
        chain += grade
    return chain + ",setsar=1"


def _filters(shot: Shot, fps: int, height: int = 720) -> str:
    base = _background(shot, fps, height)
    chain = "format=yuv420p"
    if shot.overlay:
        chain += ",ass=overlay.ass"
    if shot.layers:
        return composite(shot.layers, shot.camera, fps, shot.frames, height, base, chain)
    return base + "," + chain


def select_encoder(requested: str) -> str:
    """Probe actual encoding, since some drivers expose an incompatible SDK."""
    if requested == "libx264":
        return requested
    if requested not in ("auto", "h264_nvenc"):
        raise ValueError("Unknown H.264 encoder")
    probe = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                            "color=s=1280x720", "-frames:v", "2", "-c:v", "h264_nvenc",
                            "-preset", "p4", "-cq", "20", "-bf", "0", "-f", "null", "-"],
                           stderr=subprocess.PIPE)
    if probe.returncode == 0:
        return "h264_nvenc"
    if requested != "auto":
        raise RuntimeError(probe.stderr.decode(errors="replace")[:500])
    reason = probe.stderr.decode(errors="replace").strip().splitlines()
    message = reason[0][:240] if reason else f"FFmpeg exited with {probe.returncode}"
    message = re.sub(r"^\[[^]]+\]\s*", "", message)
    print(f"NVENC unavailable, using libx264 (CPU). {message}", file=sys.stderr)
    return "libx264"


def _segment(shot: Shot, fps: int, cache: Path, height: int = 720, encoder="libx264",
             peaks=None) -> Path:
    graph = _filters(shot, fps, height)
    filters = (["-/filter_complex", "layers.txt", "-map", "[out]"]
               if shot.layers else ["-vf", graph])
    tuning = (["-threads", "3", "-preset", "veryfast", "-crf", "20"]
              if encoder == "libx264" else ["-preset", "p4", "-cq", "20", "-b:v", "0"])
    options = [
        "-r", str(fps), "-an", "-frames:v", str(shot.frames), *filters, "-c:v", encoder,
        *tuning, "-bf", "0",
        "-pix_fmt", "yuv420p", "-video_track_timescale", str(fps * 1000),
    ]
    signature = hashlib.sha256(repr(options).encode())
    if shot.layers:
        signature.update(graph.encode())
    if shot.parallax:
        # The movement is made in Python, outside the filter graph. Raise the number
        # when the look of `parallax.frames` changes.
        signature.update(repr(("parallax", 1, shot.zoom_start, shot.zoom_end, shot.focus, shot.focus_end,
                               shot.parallax.move, shot.parallax.pivot,
                               shot.parallax.defocus)).encode())
    for source in (*(shot.parallax.files if shot.parallax else (shot.image,)),
                   shot.overlay, *(layer.image for layer in shot.layers)):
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
        inputs = ["-filter_threads", "1"]
        if shot.parallax:
            inputs += ["-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{height*16//9}x{height}",
                       "-framerate", str(fps), "-i", "-"]
        else:
            inputs += ["-i", str(shot.image)]
        if shot.layers:
            (folder / "layers.txt").write_text(graph, encoding="ascii")
            inputs += ["-filter_complex_threads", "1"]
            for layer in shot.layers:
                inputs += ["-framerate", str(fps), "-i", str(layer.image)]
        if shot.parallax:
            _feed([*inputs, *options, "segment.mp4"], folder, parallax_frames(shot, height), peaks)
        else:
            _run([*inputs, *options, "segment.mp4"], folder, peaks)
        (folder / "segment.mp4").replace(dest)
    return dest


def render(timeline: Timeline, output: Path, jobs: int = 2, *, encoder="libx264",
           preview=False, peaks=None) -> None:
    output = output.resolve()
    if output.suffix.lower() != ".mp4":
        raise ValueError("A saída deve ser MP4")
    if output.exists():
        raise FileExistsError(f"Saída já existente: {output}")
    if not shutil.which("ffmpeg"):
        raise RuntimeError("Instale o FFmpeg com libx264 e libass no PATH")
    encoder = select_encoder(encoder)
    height = 360 if preview else timeline.height
    print(f"{encoder} | {height}p")
    cache = output.parent / ".mme-cache"
    cache.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        parts = []
        def segment(shot):
            return _segment(shot, timeline.fps, cache, height, encoder, peaks)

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
        _run([*inputs, *maps, "-t", f"{duration:.8f}", "-movflags", "+faststart", str(output)], folder, peaks)
