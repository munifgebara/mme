"""Proof speaker anchors on the center-cropped artwork used by the classic layout."""
from pathlib import Path
import json
import subprocess
from tempfile import TemporaryDirectory


def scene_samples(chapters, fraction=.5):
    """Pick a time strictly before each scene ends."""
    if not chapters or not 0 <= fraction < 1:
        raise ValueError("Invalid chapters or sampling position")
    for i, chapter in enumerate(chapters, 1):
        a = round(1000*float(chapter["start_time"]))
        b = round(1000*float(chapter["end_time"]))
        if a < 0 or a >= b:
            raise ValueError(f"Bad scene interval at {i}")
        ms = min(b-1, a+round(fraction*(b-a)))
        yield f"{i:02}  /  {ms//60000:02}:{ms//1000%60:02}", ms


def scene_sheet(movie, output, columns=3, fraction=.5):
    """Review chapter coverage in one image. Pillow is only needed for the sheet."""
    path = str(Path(movie).resolve())
    raw = subprocess.check_output(["ffprobe", "-v", "error", "-show_chapters",
                                   "-of", "json", path])
    samples = scene_samples(json.loads(raw)["chapters"], fraction)
    with TemporaryDirectory() as tmp:
        panels = []
        for i, (label, ms) in enumerate(samples):
            image = Path(tmp)/f"{i}.png"
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{ms/1000:.3f}",
                            "-threads", "2", "-i", path, "-vf", "scale=384:216",
                            "-frames:v", "1", str(image)], check=True)
            panels.append((label, image, {}))
        proof_sheet(panels, output, columns)


def project_anchors(anchors, zoom=1, focus=(.5, .5), size=(1280, 720)):
    """Input coordinates are fractions of the 16:9 panel before the shot zoom."""
    if not 1 <= zoom <= 10 or min(size) <= 0 or not all(0 <= v <= 1 for v in focus):
        raise ValueError("Invalid camera or panel dimensions")
    left, top = (min(1-1/zoom, max(0, p-.5/zoom)) for p in focus)
    points = {}
    for key, (x, y) in anchors.items():
        if not (0 <= x <= 1 and 0 <= y <= 1):
            raise ValueError(f"Invalid anchor for {key}")
        u, v = (x-left)*zoom, (y-top)*zoom
        if 0 <= u < 1 and 0 <= v < 1:
            points[key] = (min(size[0]-1, round(u*size[0])), min(size[1]-1, round(v*size[1])))
    return points


def proof_sheet(panels, output, columns=3):
    """Write a private contact sheet from (label, image path, anchors) triples."""
    from PIL import Image, ImageDraw, ImageOps

    items = list(panels)
    if not items or not 1 <= columns <= 8:
        raise ValueError("Supply panels and a positive column count up to eight")
    w, h = 384, 216
    canvas = Image.new("RGB", (w*columns, (h+24)*((len(items)+columns-1)//columns)), "#0c1828")
    draw = ImageDraw.Draw(canvas)
    for i, (label, path, anchors) in enumerate(items):
        x, y = (i % columns)*w, (i // columns)*(h+24)
        with Image.open(path) as src:
            canvas.paste(ImageOps.fit(ImageOps.exif_transpose(src).convert("RGB"), (w, h)), (x, y))
        draw.text((x+8, y+h+4), str(label), fill="#ffcd43")
        for name, (u, v) in project_anchors(anchors, size=(w, h)).items():
            px, py = x+u, y+v
            draw.ellipse((px-4, py-4, px+4, py+4), fill="#ffcd43", outline="black")
            draw.text((px, py+7), str(name), fill="white", anchor="mt",
                      stroke_width=2, stroke_fill="black")
    with Path(output).open("xb") as f:
        canvas.save(f, format="PNG")
