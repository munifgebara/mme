"""Timed graphic accents for the original 1280 x 720 ASS panels."""
from math import hypot

from .comic import INK, PAPER
from .serial import connections


def inset_position(faces, size=(320, 170), margin=42):
    """Keep inset graphics clear of the header, caption band and visible faces."""
    w, h = size
    if min(w, h) <= 0 or margin < 0:
        raise ValueError("Invalid inset dimensions")
    for y in (490-h, 90):
        for x in (1280-margin-w, margin):
            if x < margin or x+w > 1280-margin or y < 90 or y+h > 490:
                continue
            if not any(x-88 <= u <= x+w+88 and y-64 <= v <= y+h+155
                       for u, v in faces.values()):
                return x, y
    return None


def progress(panel, start, duration, width=1160):
    """Continue an absolute progress bar over the current shot."""
    if not 0 <= start < start + panel.duration <= duration or not 1 <= width <= 1200:
        raise ValueError("Invalid progress range")
    x = (1280-width)//2
    panel.rect(0, panel.duration, x, 691, width, 4, INK, 2)
    a = round(width*start/duration)
    b = round(width*(start+panel.duration)/duration)
    if a:
        panel.rect(0, panel.duration, x, 691, a, 4, panel.style.accent, 3)
    for i in range(b-a):
        t = round(panel.duration*(i+.5)/(b-a))
        panel.rect(t, panel.duration, x+a+i, 691, 1, 4, panel.style.accent, 3)
    return a, b


def reveal(panel, points, *, start=0, span=1900, steps=24):
    """Reveal correspondence lines in order. Points are in panel coordinates."""
    if not points or not 0 <= start < panel.duration or span <= 0 or steps < 1:
        raise ValueError("Invalid reveal")
    for pair in points:
        if len(pair) != 2 or not all(9 <= x < 1271 and 9 <= y < 711 for x, y in pair):
            raise ValueError("Marker outside panel")
    span = min(span, panel.duration-start)
    for i in range(steps):
        t = start+round(span*i/steps)
        u = panel.duration if i == steps-1 else start+round(span*(i+1)/steps)
        for (x, y), (a, b) in connections((i+1)/steps, points):
            distance = hypot(a-x, b-y)
            if distance < 1:
                continue
            dx, dy = round(3*(y-b)/distance), round(3*(a-x)/distance)
            path = f"m {x+dx} {y+dy} l {a+dx} {b+dy} {a-dx} {b-dy} {x-dx} {y-dy}"
            panel.shape(t, u, path, panel.style.accent, 2, stroke=1)
            for px, py in ((x, y), (a, b)):
                panel.rect(t, u, px-6, py-6, 12, 12, PAPER, 2, stroke=2)
