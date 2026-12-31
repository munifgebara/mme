"""Split a still into a foreground, a completed backdrop and a depth map.

Needs the `depth` extra and local model files, which are never downloaded here.
Models run on this machine, so private artwork is not sent anywhere.
"""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

# File names inside a prepared scene folder. `depth` and `behind` are 16-bit, near is white.
PARTS = dict(front="front.png", plate="plate.png", depth="depth.png", behind="behind.png")
WIDTH = 2560


def crop169(image):
    """Center-crop to 16:9 like the renderer."""
    h, w = image.shape[:2]
    cw, ch = min(w, round(h*16/9)), min(h, round(w*9/16))
    return image[(h-ch)//2:(h-ch)//2+ch, (w-cw)//2:(w-cw)//2+cw]


def _session(path):
    import onnxruntime
    return onnxruntime.InferenceSession(str(path), providers=["CPUExecutionProvider"])


def _infer(session, image, size, mean, std):
    import cv2
    import numpy as np

    x = cv2.resize(image, size, interpolation=cv2.INTER_AREA)[..., ::-1].astype(np.float32)/255
    x = ((x-np.array(mean))/np.array(std)).astype(np.float32).transpose(2, 0, 1)[None]
    y = session.run(None, {session.get_inputs()[0].name: x})[0].squeeze()
    if y.ndim != 2 or np.ptp(y) <= 0:
        raise ValueError("The model must return one map with some contrast")
    return (y-y.min())/np.ptp(y)


def depth_meter(model):
    """Return a function that measures relative depth, with the nearest point at 1."""
    session = _session(model)
    return lambda image: _infer(session, image, (924, 518), (.485, .456, .406), (.229, .224, .225))


def cutter(model):
    """Return a function that measures how much each point belongs to a subject."""
    session = _session(model)
    return lambda image: _infer(session, image, (1024, 1024), (.5, .5, .5), (1, 1, 1))


def lama(model):
    """Return a fill function backed by a local LaMa TorchScript file."""
    import torch

    network = torch.jit.load(str(model), map_location="cpu").eval()

    def fill(image, hole):
        x = torch.from_numpy(image[..., ::-1].copy()).permute(2, 0, 1)[None].float()/255
        m = torch.from_numpy(hole.copy())[None, None].float()
        # The network only accepts sides that are multiples of eight.
        h, w = hole.shape
        pad = (0, -w % 8, 0, -h % 8)
        x, m = (torch.nn.functional.pad(v, pad, mode="replicate") for v in (x, m))
        with torch.inference_mode():
            y = network(x, m)[0, :, :h, :w].clamp(0, 1)*255
        return y.round().byte().permute(1, 2, 0).numpy()[..., ::-1].copy()

    return fill


def telea(image, hole):
    """Smear the surroundings into the hole. Enough for plain walls and small moves."""
    import cv2

    h, w = hole.shape
    size = 640, round(640*h/w)
    small = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
    mask = cv2.dilate(cv2.resize(hole, size, interpolation=cv2.INTER_NEAREST), None)
    return cv2.resize(cv2.inpaint(small, mask, 4, cv2.INPAINT_TELEA), (w, h),
                      interpolation=cv2.INTER_CUBIC)


def standing(depth):
    """Find what stands clear of its surroundings, such as a post the matte misses."""
    import cv2
    import numpy as np

    # An opening keeps the even slope of a floor and removes only narrow raised shapes.
    size = depth.shape[1]//9 | 1
    base = cv2.morphologyEx(depth.astype(np.float32), cv2.MORPH_OPEN, np.ones((size, size)),
                            borderType=cv2.BORDER_REPLICATE)
    return np.clip((depth-base-.09)/.05, 0, 1).astype(np.float32)


def whole(alpha, least=.008):
    """Drop loose scraps. Half a face in front of its own faded copy looks like a ghost."""
    import cv2
    import numpy as np

    small = cv2.resize(alpha, (640, 360), interpolation=cv2.INTER_AREA)
    count, marks, stats, _ = cv2.connectedComponentsWithStats((small > .5).astype(np.uint8))
    keep = np.isin(marks, [i for i in range(1, count) if stats[i][4] >= least*640*360])
    keep = cv2.dilate(keep.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(np.float32)
    return alpha*cv2.resize(keep, alpha.shape[::-1], interpolation=cv2.INTER_LINEAR)


def split(image, depth, matte, fill=telea, measure=None, solid_areas=(), far_areas=()):
    """Build the four planes of a scene from one BGR still and its two maps.

    With `measure`, the completed backdrop gets a depth map of its own. That keeps walls
    straight behind the figures. Otherwise the depth is interpolated across the gap.
    `solid_areas` are polygons of (x, y) panel fractions that belong to the foreground,
    such as a laptop screen the matte took for scenery. `far_areas` belong to the backdrop,
    such as distant faces the matte only half selected.
    """
    import cv2
    import numpy as np

    h, w = image.shape[:2]
    unit = w/1280
    guide = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)/255
    alpha = cv2.resize(matte.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    # Half-transparent interiors would show the plate through a shirt or a table.
    alpha = np.clip((alpha-.35)/.4, 0, 1)
    alpha = np.maximum(alpha, cv2.resize(standing(depth), (w, h), interpolation=cv2.INTER_CUBIC))
    alpha = whole(alpha)
    for area in far_areas:
        cv2.fillPoly(alpha, [np.round(np.array(area)*(w, h)).astype(np.int32)], 0, cv2.LINE_AA)
    for area in solid_areas:
        cv2.fillPoly(alpha, [np.round(np.array(area)*(w, h)).astype(np.int32)], 1, cv2.LINE_AA)
    # Snap the edge to the ink outline (guided filter).
    box = lambda v: cv2.blur(v, (int(4*unit) | 1,)*2)
    mg, ma = box(guide), box(alpha)
    a = (box(guide*alpha)-mg*ma)/(box(guide*guide)-mg*mg+1e-3)
    alpha = np.clip(box(a)*guide+box(ma-a*mg), 0, 1)
    alpha = np.clip((alpha-.3)/.55, 0, 1)

    # Work on a small map. It only has to describe slow movement.
    sw, sh = 640, 360
    small = cv2.resize(depth.astype(np.float32), (sw, sh), interpolation=cv2.INTER_AREA)
    solid = cv2.resize(alpha, (sw, sh), interpolation=cv2.INTER_AREA)
    grow = lambda mask, r: cv2.dilate(mask.astype(np.uint8), np.ones((2*r+1, 2*r+1), np.uint8))
    # Carry the depth of the figure past its outline, so the silhouette moves as one piece.
    # The map wavers at the outline itself, so take the values from further inside.
    inside = cv2.erode((solid > .5).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    near = cv2.GaussianBlur(_fill(small, ~inside), (0, 0), 5)
    # Hide the outline too, or its ink would stay behind as a ghost.
    work = 1280, round(1280*h/w)
    edge = cv2.resize(alpha, work, interpolation=cv2.INTER_AREA)
    hole = cv2.dilate((edge > .03).astype(np.uint8), np.ones((9, 9), np.uint8))
    patch = fill(cv2.resize(image, work, interpolation=cv2.INTER_AREA), hole)
    patch = cv2.resize(patch, (w, h), interpolation=cv2.INTER_CUBIC).astype(np.float32)
    soft = cv2.resize(cv2.GaussianBlur(hole.astype(np.float32), (0, 0), 1), (w, h))[..., None]
    plate = image*(1-soft)+patch*soft
    plate = np.round(plate).astype(np.uint8)

    around = grow(solid > .03, 5) > 0
    if measure and 0 < around.mean() < .9:
        behind = cv2.resize(measure(plate).astype(np.float32), (sw, sh), interpolation=cv2.INTER_AREA)
        # Each map has its own scale. Match them where both show the same scenery.
        behind = np.polyval(np.polyfit(behind[~around], small[~around], 1), behind).astype(np.float32)
    else:
        behind = _fill(small, around)
    behind = np.minimum(cv2.GaussianBlur(behind, (0, 0), 1.5), np.maximum(near, small))
    front = np.dstack((image, np.round(alpha*255).astype(np.uint8)))
    deep = lambda v: np.round(np.clip(v, 0, 1)*65535).astype(np.uint16)
    return dict(front=front, plate=plate, depth=deep(near), behind=deep(behind))


def _fill(values, hole):
    """Extend known values into a hole, from coarse to fine."""
    import cv2
    import numpy as np

    known = (~hole).astype(np.float32)
    if known.min() > 0 or known.max() == 0:
        return values
    levels = [(values*known, known)]
    while min(levels[-1][0].shape) > 2:
        v, k = levels[-1]
        levels.append((cv2.pyrDown(v), cv2.pyrDown(k)))
    v, k = levels[-1]
    result = v/np.maximum(k, 1e-6)
    for v, k in reversed(levels[:-1]):
        up = cv2.resize(result, v.shape[::-1], interpolation=cv2.INTER_LINEAR)
        result = np.where(k > 1e-3, v/np.maximum(k, 1e-6), 0)*np.minimum(k, 1)+up*(1-np.minimum(k, 1))
    return np.where(hole, result, values).astype(np.float32)


def prepare(image, output, depth_model, matte_model, fill=telea, solid_areas=(), far_areas=()):
    """Write the planes of one still to a new folder and return its path."""
    import cv2
    import numpy as np

    output = Path(output)
    if output.exists():
        raise FileExistsError(f"Scene already exists: {output}")
    # imread does not open paths with accents on Windows.
    pixels = cv2.imdecode(np.fromfile(str(image), np.uint8), cv2.IMREAD_COLOR)
    if pixels is None:
        raise ValueError(f"Unreadable still: {image}")
    pixels = crop169(pixels)
    if pixels.shape[1] > WIDTH:
        pixels = cv2.resize(pixels, (WIDTH, WIDTH*9//16), interpolation=cv2.INTER_AREA)
    measure = depth_meter(depth_model)
    planes = split(pixels, measure(pixels), cutter(matte_model)(pixels), fill, measure,
                   solid_areas, far_areas)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp)/"scene"
        folder.mkdir()
        for name, plane in planes.items():
            ok, data = cv2.imencode(".png", plane)
            if not ok:
                raise RuntimeError(f"Could not encode {name}")
            data.tofile(str(folder/PARTS[name]))
        folder.rename(output)
    return output


def main():
    parser = argparse.ArgumentParser(description="Prepare stills for depth parallax")
    parser.add_argument("images", nargs="+", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True, help="Folder for the scenes")
    parser.add_argument("--depth-model", type=Path, required=True, help="Depth Anything V2 Small, ONNX")
    parser.add_argument("--matte-model", type=Path, required=True, help="IS-Net general use, ONNX")
    parser.add_argument("--fill-model", type=Path, help="LaMa, TorchScript. Without it the fill is a plain smear")
    args = parser.parse_args()
    try:
        fill = lama(args.fill_model) if args.fill_model else telea
        for image in args.images:
            print(prepare(image, args.output/image.stem, args.depth_model, args.matte_model,
                          fill))
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(f"Error: {exc}")


if __name__ == "__main__":
    main()
