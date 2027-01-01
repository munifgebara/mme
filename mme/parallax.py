"""Slide the planes of a prepared still at different speeds. Needs the `depth` extra."""

from dataclasses import dataclass
from pathlib import Path

from .depth import PARTS
from .variety import window


@dataclass(frozen=True)
class Parallax:
    scene: Path
    move: tuple[float, float, float] = (0, 0, 0)
    pivot: float = .5
    defocus: float = 0

    @property
    def files(self):
        return tuple(self.scene/name for name in PARTS.values())


def parse_parallax(value, base, context):
    if not isinstance(value, dict) or value.keys()-{"scene", "move", "pivot", "defocus"}:
        raise ValueError(f"Invalid parallax at {context}")

    def number(n, low, high):
        if type(n) not in (int, float) or not low <= n <= high:
            raise ValueError(f"{context} must stay between {low} and {high}")
        return n

    if not isinstance(value.get("scene"), str):
        raise ValueError(f"{context}.scene requires a prepared folder")
    move = value.get("move", [0, 0, 0])
    if not isinstance(move, list) or len(move) != 3:
        raise ValueError(f"{context}.move requires x, y and depth")
    result = Parallax((base/value["scene"]).resolve(), tuple(number(n, -.2, .2) for n in move),
                      number(value.get("pivot", .5), 0, 1), number(value.get("defocus", 0), 0, 8))
    for path in result.files:
        if not path.is_file():
            raise ValueError(f"Missing scene plane at {path}")
    return result


def _read(path):
    import cv2
    import numpy as np

    data = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_UNCHANGED)
    if data is None:
        raise ValueError(f"Unreadable plane: {path}")
    return data


def depth_at(scene, point):
    """Return the depth of what shows at a (x, y) point given in panel fractions."""
    return _at(scene, "behind" if in_backdrop(scene, point) else "depth", point)/65535


def in_backdrop(scene, point):
    """Tell if the point shows the backdrop, such as a person the matte left there."""
    return _at(scene, "front", point) < 128


def _at(scene, part, point):
    plane = _read(Path(scene)/PARTS[part])
    h, w = plane.shape[:2]
    value = plane[min(h-1, int(point[1]*h)), min(w-1, int(point[0]*w))]
    return float(value[3] if part == "front" else value)


def _filled(scene, view):
    """Return the share of the frame that figures cover."""
    alpha = _read(Path(scene)/PARTS["front"])[..., 3]
    h, w = alpha.shape
    left, top, size = window(max(view["zoom"]), view["focus"])
    part = alpha[int(top*h):int((top+size)*h), int(left*w):int((left+size)*w)]
    return float((part > 127).mean())


def frames(shot, height):
    """Yield BGR frames. The plane at `pivot` follows the ordinary camera exactly."""
    import cv2
    import numpy as np

    plan = shot.parallax
    front, plate, near, behind = (_read(path) for path in plan.files)
    width = height*16//9
    size = width*2, height*2
    limit = round(size[0]*max(shot.zoom_start, shot.zoom_end))
    if front.shape[1] > limit:
        small = limit, round(limit*9/16)
        front, plate = (cv2.resize(p, small, interpolation=cv2.INTER_AREA) for p in (front, plate))
    if plan.defocus:
        # Only what lies beyond the pivot loses focus. The floor around the feet stays sharp.
        far = np.clip((plan.pivot-.1-behind.astype(np.float32)/65535)/.25, 0, 1)
        far = cv2.resize(far, plate.shape[1::-1], interpolation=cv2.INTER_LINEAR)[..., None]
        soft = cv2.GaussianBlur(plate, (0, 0), plan.defocus*plate.shape[1]/1280)
        plate = np.round(plate*(1-far)+soft*far).astype(np.uint8)
    # Premultiply, otherwise the interpolation brings back a rim of the old background.
    alpha = front[..., 3:].astype(np.uint16)
    front = np.dstack(((front[..., :3]*alpha+127)//255, alpha)).astype(np.uint8)
    near, behind = (d.astype(np.float32)/65535-plan.pivot for d in (near, behind))
    # Displacements vary slowly, so a small grid is enough.
    gw, gh = 640, 360
    u, v = np.meshgrid((np.arange(gw, dtype=np.float32)+.5)/gw, (np.arange(gh, dtype=np.float32)+.5)/gh)
    gu, gv = np.meshgrid((np.arange(size[0], dtype=np.float32)+.5)/size[0],
                         (np.arange(size[1], dtype=np.float32)+.5)/size[1])
    start, end = shot.focus, shot.focus_end or shot.focus
    for i in range(shot.frames):
        t = i/max(1, shot.frames-1)
        zoom = shot.zoom_start+(shot.zoom_end-shot.zoom_start)*t
        fx, fy = (a+(b-a)*t for a, b in zip(start, end))
        left, top = (min(1-1/zoom, max(0, p-.5/zoom)) for p in (fx, fy))
        mx, my, mz = (m*(t-.5) for m in plan.move)

        def warp(image, depth):
            x0, y0 = left+u/zoom, top+v/zoom
            ax, ay = mx+mz*(x0-fx), my+mz*(y0-fy)
            dh, dw = depth.shape
            dx = dy = np.zeros_like(x0)
            for _ in range(4):
                d = cv2.remap(depth, (x0-dx)*dw-.5, (y0-dy)*dh-.5, cv2.INTER_LINEAR,
                              borderMode=cv2.BORDER_REPLICATE)
                dx, dy = d*ax, d*ay
            dx, dy = (cv2.resize(d, size, interpolation=cv2.INTER_LINEAR) for d in (dx, dy))
            ih, iw = image.shape[:2]
            return cv2.remap(image, (left+gu/zoom-dx)*iw-.5, (top+gv/zoom-dy)*ih-.5,
                             cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

        back, fore = warp(plate, behind), warp(front, near)
        rest = 255-fore[..., 3]
        mixed = cv2.add(fore[..., :3], cv2.multiply(back, cv2.merge((rest,)*3), scale=1/255))
        yield cv2.resize(mixed, (width, height), interpolation=cv2.INTER_AREA)


# Travel per second between the nearest and the farthest plane, as a share of the panel width.
TRAVEL = .009
LONGEST = .06


def moves(shots, views):
    """Add depth movement to the views made by `variety.framings`.

    A shot has `scene` (prepared folder or None), `length` in ms, and the same optional
    `faces` and `speaker`. `depth_scale` below 1 calms a crowded still. The speaker's plane
    holds still, so balloon tails stay on the mouth while the backdrop slides. Zoom and
    focus leave room for the slide. The backdrop stays sharp when one of the `faces` is in it
    or when hardly any figure is in the frame.
    """
    if len(shots) != len(views):
        raise ValueError("Expected one view for each shot")
    result, side = [], 1
    for shot, view in zip(shots, views):
        view = dict(view)
        if shot.get("scene"):
            # Past this zoom, a tight insert would magnify the slide too.
            tight = min(1, 1.8/max(view["zoom"]))
            travel = min(LONGEST, TRAVEL*shot["length"]/1000)*tight*shot.get("depth_scale", 1)
            face = (shot.get("faces") or {}).get(shot.get("speaker"))
            pivot = round(depth_at(shot["scene"], face), 4) if face else .4
            side = -side
            # Narration also pushes in. During speech the frame only slides.
            move = [round(side*travel, 5), 0, 0 if face else round(travel/2, 5)]
            view.update(room(view, move, pivot))
            soft = min(view["zoom"]) >= 1.3 and _filled(shot["scene"], view) >= .08 and not any(
                in_backdrop(shot["scene"], point) for point in (shot.get("faces") or {}).values())
            view["parallax"] = dict(scene=str(shot["scene"]), move=move, pivot=pivot,
                                    defocus=1.6 if soft else 0)
        result.append(view)
    return result


def room(view, move, pivot):
    """Return zoom and focus that never show past the edge of the still."""
    # Half of the move on each side of the middle frame, at the depth farthest from the pivot.
    x, y = ((abs(m)+abs(move[2]))/2*max(pivot, 1-pivot) for m in move[:2])
    least = 1/(1-2*max(x, y))
    zoom = [max(least, z) for z in view["zoom"]]
    edges = [(.5/min(zoom)+m, 1-.5/min(zoom)-m) for m in (x, y)]
    fit = lambda point: [min(max(p, lo), max(lo, hi)) for p, (lo, hi) in zip(point, edges)]
    result = dict(zoom=zoom, focus=fit(view["focus"]))
    if "focus_end" in view:
        result["focus_end"] = fit(view["focus_end"])
    return result
