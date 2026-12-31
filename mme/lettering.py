"""Lettering in 1280 × 720 design units, independent of shot timing."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Style:
    ink: str = "0C1828"
    paper: str = "FFF5DD"
    accent: str = "FFCD43"
    font: str = "Arial"
    display: str = "Impact"
    margin: int = 44
    size: int = 35
    dots: float = 0

    def __post_init__(self):
        if not all(type(v) is int for v in (self.margin, self.size)):
            raise ValueError("Font size and margin must be integers")
        if type(self.dots) not in (int, float):
            raise ValueError("Dot strength must be numeric")
        if not (0 <= self.dots <= 1 and 32 <= self.margin <= 100 and 26 <= self.size <= 42):
            raise ValueError("Invalid dot strength, safe margin or font size")


def measure(text, size):
    # Conservative advances for bold Latin lettering in libass.
    units = sum(.33 if c in " iíìîïl!.,:;|'" else .91 if c in "WMwm@%&" else
                .72 if c.isupper() else .57 for c in text)
    return round(size * units)


def wrap(text, size, width):
    """Use the fewest lines that fit, then even out their widths."""
    if not text.strip():
        raise ValueError("Empty lettering")
    lines = []
    for paragraph in text.splitlines():
        rows = _greedy(paragraph, size, width)
        lo, hi = max((measure(w, size) for w in paragraph.split()), default=width), width
        while len(rows) > 1 and lo < hi:
            middle = (lo+hi)//2
            attempt = _greedy(paragraph, size, middle)
            if len(attempt) <= len(rows):
                rows, hi = attempt, middle
            else:
                lo = middle+1
        lines.extend(rows)
    return lines


def _greedy(text, size, width):
    lines = []
    for paragraph in text.splitlines():
        current = ""
        for word in paragraph.split():
            tentative = f"{current} {word}".strip()
            if measure(tentative, size) <= width:
                current = tentative
                continue
            if current:
                lines.append(current)
            current = ""
            for char in word:
                if measure(current + char, size) > width:
                    lines.append(current)
                    current = ""
                current += char
        if current:
            lines.append(current)
    return lines


def clamp(value, lo, hi):
    return min(max(round(value), lo), hi)


@dataclass(frozen=True)
class Balloon:
    x: int
    y: int
    w: int
    h: int
    lines: tuple[str, ...]
    tip: tuple[int, int] | None


def layout(style, text, speaker, faces, label=None):
    """Match by ID only. A speaker outside the crop has no tail."""
    size, m = style.size, style.margin
    lines = wrap(text, size, 525)
    name = label or speaker
    w = max(222, measure(name.upper(), 23)+54, max(measure(s, size) for s in lines)+56)
    h = 63 + (size+3)*len(lines)
    if h > 720-2*m or w > 1280-2*m:
        raise ValueError("Split the dialogue into shorter cues")
    visible = {k: (round(x), round(y)) for k, (x, y) in faces.items()
               if m <= x <= 1280-m and m <= y <= 720-m}
    mouth = visible.get(speaker)
    x, y = mouth or (640, 720-m-h-65)
    left = clamp(x-w/2, m, 1280-m-w)
    top = clamp(y+78, m, 720-m-h)
    # Keep the tip by the mouth. When there is too little space below the
    # speaker, try either side before placing the balloon above the face.
    candidates = []

    def consider(a, b, tip, penalty):
        if not (m <= a <= 1280-m-w and m <= b <= 720-m-h):
            return
        for fx, fy in visible.values():
            overlap = (max(0, min(a+w, fx+69)-max(a, fx-69)) *
                       max(0, min(b+h, fy+38)-max(b, fy-137)))
            penalty += overlap
        candidates.append((penalty, a, b, tip))

    if not mouth or top >= y+51:
        for dx in (0, -w*.22, w*.22, -w*.4, w*.4):
            for dy in (0, 35, 70, 105, 140):
                a = clamp(left + dx, m, 1280-m-w)
                b = clamp(top + dy, m, 720-m-h)
                tip = (x, y+21) if mouth else None
                consider(a, b, tip, abs(a+w/2-x)*.28 + abs(b-top))
    if mouth:
        for sign in (-1, 1):
            a = x + sign*98 - (w if sign < 0 else 0)
            b = clamp(y-h/2, m, 720-m-h)
            consider(a, b, (x+sign*25, y), 190)
        consider(left, y-h-192, (x, y-144), 250)
    if not candidates:
        raise ValueError("Split the dialogue to keep the speaker visible")
    _, a, b, tip = min(candidates)
    return Balloon(a, b, w, h, tuple(lines), tip)
