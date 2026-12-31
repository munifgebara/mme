"""Validação de roteiro e quantização das marcações absolutas do áudio."""

import json
from dataclasses import dataclass
from pathlib import Path

from .layers import Key, Layer, parse_layers
from .parallax import Parallax, parse_parallax
from .sync import read_srt


@dataclass(frozen=True)
class Shot:
    image: Path
    frames: int
    zoom_start: float
    zoom_end: float
    focus: tuple[float, float]
    overlay: Path | None
    layers: tuple[Layer, ...] = ()
    camera: tuple[Key, ...] = ()
    focus_end: tuple[float, float] | None = None
    parallax: Parallax | None = None


@dataclass(frozen=True)
class Timeline:
    fps: int
    shots: tuple[Shot, ...]
    audio: Path | None
    subtitles: Path | None
    subtitle_offset_ms: int = 0
    height: int = 720

    @property
    def frames(self) -> int:
        return sum(shot.frames for shot in self.shots)


def _fields(obj: object, allowed: set[str], context: str) -> None:
    if not isinstance(obj, dict):
        raise ValueError(f"{context} deve ser um objeto JSON")
    unknown = obj.keys() - allowed
    if unknown:
        raise ValueError(f"{context} contém campos desconhecidos: {sorted(unknown)}")


def _media(base: Path, value: object, suffixes: set[str], field: str) -> Path:
    if not isinstance(value, str) or Path(value).suffix.lower() not in suffixes:
        raise ValueError(f"{field} requer um arquivo com extensão em {sorted(suffixes)}")
    path = (base / value).resolve()
    if not path.is_file():
        raise ValueError(f"{field}: arquivo ausente em {path}")
    return path


def load(path: Path) -> Timeline:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    _fields(data, {"version", "fps", "shots", "audio", "subtitles", "subtitle_offset_ms", "height"}, "roteiro")
    if type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("version deve ser 1")
    height = data.get("height", 720)
    if type(height) is not int or height not in (720, 1080):
        raise ValueError("height must be 720 or 1080")
    fps = data.get("fps", 24)
    if type(fps) is not int or not 1 <= fps <= 60:
        raise ValueError("fps deve ser inteiro entre 1 e 60")
    if not isinstance(data.get("shots"), list) or not data["shots"]:
        raise ValueError("shots deve conter pelo menos um plano")

    audio = None
    if "audio" in data:
        audio = _media(path.parent, data["audio"], {".wav", ".mp3", ".flac", ".m4a"}, "audio")

    subtitles = None
    if "subtitles" in data:
        subtitles = _media(path.parent, data["subtitles"], {".srt"}, "subtitles")
    shots = []
    previous = 0
    for i, item in enumerate(data["shots"]):
        field = f"shots[{i}]"
        _fields(item, {"image", "end_ms", "zoom", "focus", "focus_end", "overlay", "layers", "camera",
                       "parallax"}, field)
        end = item.get("end_ms")
        if type(end) is not int:
            raise ValueError(f"{field}.end_ms deve ser inteiro")
        # Arredondar a posição absoluta evita acumular erro a cada corte.
        stop = (end * fps + 500) // 1000
        if stop <= previous:
            raise ValueError(f"{field}.end_ms deve avançar pelo menos um quadro")
        zoom = item.get("zoom", [1, 1])
        if not isinstance(zoom, list) or len(zoom) != 2 or not all(
            type(z) in (float, int) and 1 <= z <= 10 for z in zoom
        ):
            raise ValueError(f"{field}.zoom requer dois fatores entre 1 e 10")
        focus = item.get("focus", [0.5, 0.5])
        focus_end = item.get("focus_end", focus)
        for name, point in (("focus", focus), ("focus_end", focus_end)):
            if not isinstance(point, list) or len(point) != 2 or not all(
                type(n) in (float, int) and 0 <= n <= 1 for n in point
            ):
                raise ValueError(f"{field}.{name} requer duas coordenadas entre 0 e 1")
        overlay = None
        if "overlay" in item:
            overlay = _media(path.parent, item["overlay"], {".ass"}, field + ".overlay")
        image = _media(path.parent, item.get("image"), {".png", ".jpg", ".jpeg", ".mp4"}, field + ".image")
        layers, camera = parse_layers(item, path.parent, stop - previous, field)
        parallax = None
        if "parallax" in item:
            if image.suffix.lower() == ".mp4":
                raise ValueError(f"{field}.parallax requires a still")
            parallax = parse_parallax(item["parallax"], path.parent, field + ".parallax")
        shots.append(Shot(image, stop - previous, *zoom, tuple(focus), overlay, layers, camera,
                          tuple(focus_end) if focus_end != focus else None, parallax))
        previous = stop
    offset = data.get("subtitle_offset_ms", 0)
    if type(offset) is not int or ("subtitle_offset_ms" in data and not subtitles):
        raise ValueError("subtitle_offset_ms requer um inteiro e um arquivo SRT")
    if subtitles:
        cues = read_srt(subtitles, offset)
        if cues[-1][1] * fps > previous * 1000:
            raise ValueError("A legenda ultrapassa o último quadro")
    return Timeline(fps, tuple(shots), audio, subtitles, offset, height)
