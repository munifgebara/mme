"""Proof speaker anchors on the center-cropped artwork used by the classic layout."""
from pathlib import Path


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
