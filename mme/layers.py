"""Keyframed PNG planes. Coordinates are in the 1280 × 720 design space."""

from dataclasses import dataclass
from math import hypot, ceil, floor
from pathlib import Path
import struct


@dataclass(frozen=True)
class Key:
    frame: int
    x: float
    y: float
    scale: float = 1
    rotation: float = 0
    ease: str = "smooth"


@dataclass(frozen=True)
class Layer:
    image: Path
    size: tuple[int, int]
    depth: int
    anchor: tuple[float, float]
    start: int
    end: int
    parallax: float
    keys: tuple[Key, ...]


def _number(value, low, high, field):
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f"{field} must be between {low} and {high}")
    return value


def _integer(value, low, high, field):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{field} must be an integer between {low} and {high}")
    return value


def _keys(items, first, end, field, camera=False):
    if not isinstance(items, list) or not items:
        raise ValueError(f"{field} requires keyframes")
    result = []
    allowed = {"frame", "x", "y", "ease"}
    if not camera:
        allowed.update(("scale", "rotation"))
    for i, item in enumerate(items):
        where = f"{field}[{i}]"
        if not isinstance(item, dict) or item.keys() - allowed:
            raise ValueError(f"Invalid keyframe at {where}")
        frame = _integer(item.get("frame"), first, end-1, where + ".frame")
        ease = item.get("ease", "smooth")
        if ease not in ("smooth", "hold", "linear"):
            raise ValueError(f"{where}.ease must be smooth, hold or linear")
        result.append(Key(frame,
                          _number(item.get("x"), -32768, 32768, where + ".x"),
                          _number(item.get("y"), -32768, 32768, where + ".y"),
                          _number(item.get("scale", 1), .01, 32, where + ".scale"),
                          _number(item.get("rotation", 0), -36000, 36000, where + ".rotation"),
                          ease))
        first = frame + 1
    return tuple(result)


def parse_layers(item, base, frames, context):
    planes = item.get("layers", [])
    if not isinstance(planes, list):
        raise ValueError(f"{context}.layers must be an array")
    camera = ()
    if "camera" in item:
        if not planes:
            raise ValueError(f"{context}.camera requires layers")
        camera = _keys(item["camera"], 0, frames, context + ".camera", camera=True)
    parsed = []
    for i, plane in enumerate(planes):
        field = f"{context}.layers[{i}]"
        allowed = {"image", "depth", "anchor", "start_frame", "end_frame", "parallax", "keyframes"}
        if not isinstance(plane, dict) or plane.keys() - allowed:
            raise ValueError(f"Invalid layer at {field}")
        name = plane.get("image")
        if not isinstance(name, str) or Path(name).suffix.lower() != ".png":
            raise ValueError(f"{field}.image requires a PNG file")
        path = (base / name).resolve()
        if not path.is_file():
            raise ValueError(f"Missing layer at {path}")
        with path.open("rb") as stream:
            header = stream.read(24)
        if len(header) != 24 or not header.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"):
            raise ValueError(f"Invalid PNG header at {path}")
        size = struct.unpack(">II", header[16:])
        if not all(0 < n <= 16384 for n in size):
            raise ValueError(f"Invalid PNG dimensions at {path}")
        anchor = plane.get("anchor", [.5, .5])
        if not isinstance(anchor, list) or len(anchor) != 2:
            raise ValueError(f"{field}.anchor requires two coordinates")
        anchor = tuple(_number(n, 0, 1, field + ".anchor") for n in anchor)
        start = _integer(plane.get("start_frame", 0), 0, frames-1, field + ".start_frame")
        end = _integer(plane.get("end_frame", frames), start+1, frames, field + ".end_frame")
        depth = _integer(plane.get("depth", 0), -32768, 32768, field + ".depth")
        factor = _number(plane.get("parallax", 1), 0, 32, field + ".parallax")
        keys = _keys(plane.get("keyframes"), start, end, field + ".keyframes")
        parsed.append(Layer(path, size, depth, anchor, start, end, factor, keys))
    return tuple(sorted(parsed, key=lambda plane: plane.depth)), camera


def _curve(keys, attr):
    # FFmpeg perspective counts input frames from one. The script starts at zero.
    if not keys:
        return "0"
    values = [getattr(k, attr) for k in keys]
    if min(values) == max(values):
        return str(values[0])
    # Sum clamped increments, so each segment holds its value at both ends.
    terms = [str(values[0])]
    for a, b in zip(keys, keys[1:]):
        delta = getattr(b, attr) - getattr(a, attr)
        if not delta:
            continue
        t = f"clip((in-1-{a.frame})/{b.frame-a.frame},0,1)"
        if a.ease == "smooth":
            t = f"((1-cos(PI*{t}))/2)"
        elif a.ease == "hold":
            t = f"gte(in-1,{b.frame})"
        terms.append(f"({delta})*{t}")
    return "(" + "+".join(terms) + ")"


def _bounds(layer, camera, ratio):
    # Transform only the portion of the canvas the layer can reach. A bounding
    # circle encloses every intermediate angle, even on a full turn.
    radius = hypot(*(n * max(a, 1-a) for n, a in zip(layer.size, layer.anchor)))
    radius *= max(k.scale for k in layer.keys)
    bounds = []
    for attr, length in (("x", 1280), ("y", 720)):
        positions = [getattr(k, attr) for k in layer.keys]
        offsets = [getattr(k, attr)*layer.parallax for k in camera] or [0]
        lo = max(0, floor((min(positions)-max(offsets)-radius)*ratio)-2)
        hi = min(round(length*ratio), ceil((max(positions)-min(offsets)+radius)*ratio)+2)
        if hi <= lo:
            return None
        bounds.append((lo, hi-lo))
    return bounds


def composite(layers, camera, fps, frames, height, base, finish):
    """Build a filter graph with one input per plane after the backdrop."""
    ratio = height / 720
    graph = [f"[0:v]{base},format=gbrp[base]"]
    previous = "base"
    for index, layer in enumerate(layers, 1):
        bounds = _bounds(layer, camera, ratio)
        if not bounds:
            continue
        (left, width), (top, h) = bounds
        w0, h0 = layer.size
        ax, ay = layer.anchor[0]*w0+2, layer.anchor[1]*h0+2
        wpad, hpad = max(width, w0+4), max(h, h0+4)
        scale = f"({_curve(layer.keys, 'scale')}*{ratio})"
        angle = f"({_curve(layer.keys, 'rotation')}*PI/180)"
        co, si = f"cos({angle})", f"sin({angle})"
        x, y = [f"(({_curve(layer.keys, attr)}-({_curve(camera, attr)})*{layer.parallax})*{ratio}-{offset})"
                for attr, offset in (("x", left), ("y", top))]
        corners = []
        for i, (u, v) in enumerate(((0, 0), (wpad, 0), (0, hpad), (wpad, hpad))):
            dx, dy = u-ax, v-ay
            corners += [f"x{i}='{x}+{scale}*(({dx})*{co}-({dy})*{si})'",
                        f"y{i}='{y}+{scale}*(({dx})*{si}+({dy})*{co})'"]
        repeat = f"loop=loop={frames-1}:size=1:start=0,settb=1/{fps},setpts=N"
        dynamic = len(layer.keys) > 1 or (camera and layer.parallax)
        chain = ["format=rgba", f"pad={wpad}:{hpad}:2:2:color=black@0", "format=gbrap"]
        if dynamic:
            chain.append(repeat)
        chain += ["perspective=sense=destination:eval=frame:" + ":".join(corners),
                  f"crop={width}:{h}:0:0"]
        if not dynamic:
            chain.append(repeat)
        graph.append(f"[{index}:v]" + ",".join(chain) + f"[sprite{index}]")
        graph.append(f"[{previous}][sprite{index}]overlay=x={left}:y={top}:format=gbrp:"
                     f"enable='between(n,{layer.start},{layer.end-1})'[mix{index}]")
        previous = f"mix{index}"
    graph.append(f"[{previous}]{finish}[out]")
    return ";\n".join(graph)
