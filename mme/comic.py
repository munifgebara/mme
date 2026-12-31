"""Objetos de quadrinhos com tempos locais em milissegundos, para o filtro ASS."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from .lettering import Style, clamp, layout, measure, wrap

INK = "0C1828"
GOLD = "FFCD43"
PAPER = "FFF3D5"
TEAL = "64E5D6"

HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Ink,Arial,36,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def clock(ms: int) -> str:
    minutes, cs = divmod(max(0, round(ms / 10)), 6000)
    return f"{minutes//60}:{minutes%60:02}:{cs//100:02}.{cs%100:02}"


def color(rgb: str) -> str:
    return "&H" + rgb[4:6] + rgb[2:4] + rgb[:2] + "&"


class Panel:
    def __init__(self, duration: int, style=Style()):
        self.style = style
        self.duration = duration
        self.events = []

    def add(self, t, u, layer, tags, content):
        start, end = clock(t), clock(min(u, self.duration))
        if end != start and u > max(0, t) and t < self.duration:
            line = f"Dialogue: {layer},{start},{end},Ink,,0,0,0,,"
            self.events.append(line + "{" + tags + "}" + content)

    def shape(self, t, u, path, fill=INK, layer=1, fx="", stroke=0):
        tags = rf"\an7\pos(0,0)\p1\bord{stroke}\3c{color(self.style.ink)}\c{color(fill)}{fx}"
        self.add(t, u, layer, tags, path)

    def rect(self, t, u, x, y, w, h, fill=INK, layer=1, fx="", stroke=0):
        path = f"m {x} {y} l {x+w} {y} {x+w} {y+h} {x} {y+h}"
        self.shape(t, u, path, fill, layer, fx, stroke)

    def text(self, t, u, x, y, text, size, fill=PAPER, font="Arial", layer=5, fx="", align=5):
        clean = text.replace("\\", " ").replace("{", "(").replace("}", ")").replace("\n", r"\N")
        tags = rf"\an{align}\pos({x},{y})\fn{font}\fs{size}\c{color(fill)}{fx}"
        self.add(t, u, layer, tags, clean)

    def frame(self):
        for thickness, fill in [(16, self.style.ink), (9, self.style.paper)]:
            for x, y, w, h in [(0, 0, 1280, thickness), (0, 720-thickness, 1280, thickness),
                               (0, 0, thickness, 720), (1280-thickness, 0, thickness, 720)]:
                self.rect(0, self.duration, x, y, w, h, fill, 10 + (fill == self.style.paper))

    def caption(self, t, u, text, x=54, y=54, fill=None):
        s = self.style
        lines = wrap(text.upper(), 31, 1280-2*s.margin-46)
        w, h = max(measure(line, 31) for line in lines)+46, 20+34*len(lines)
        if h > 720-2*s.margin:
            raise ValueError("Caption exceeds the safe area")
        x, y = clamp(x, s.margin, 1280-w-s.margin), clamp(y, s.margin, 720-h-s.margin)
        self.rect(t, u, x+6, y+6, w, h, s.ink, 4)
        self.rect(t, u, x, y, w, h, fill or s.accent, 4, stroke=3)
        self.text(t, u, x+w//2, y+h//2, "\n".join(lines), 31, s.ink, s.font, fx=r"\i1")

    def narration(self, t, u, text, size=32, bottom=676):
        """Fit a low caption to its text so that it hides less of the artwork.

        Return (x, y, width, height) for layout checks.
        """
        s = self.style
        if not 26 <= size <= 42:
            raise ValueError("Narration size must be in [26, 42]")
        lines = wrap(text, size, 860)
        w = max(measure(line, size) for line in lines)+58
        h = (size+5)*len(lines)+22
        x, y = (1280-w)//2, bottom-h
        if y < s.margin or bottom > 720-s.margin:
            raise ValueError("Narration exceeds the safe area")
        self.rect(t, u, x, y, w, h, INK, 3)
        self.rect(t, u, x, y, 7, h, s.accent, 4)
        self.text(t, u, 643, y+h//2, "\n".join(lines), size, PAPER, s.font)
        return x, y, w, h

    def effect(self, t, u, x, y, text, size=76, fill=None):
        s = self.style
        if not 24 <= size <= 144:
            raise ValueError("Effect size must be in [24, 144]")
        lines = wrap(text.upper(), size, 1280-2*s.margin-30)
        w, h = max(measure(line, size) for line in lines)+30, len(lines)*size+20
        if h > 720-2*s.margin:
            raise ValueError("Effect exceeds the safe area")
        x = clamp(x, s.margin+w//2, 1280-s.margin-w//2)
        y = clamp(y, s.margin+h//2, 720-s.margin-h//2)
        fx = (rf"\bord4\3c{color(s.ink)}\shad4\4c{color(s.ink)}"
              r"\fad(70,80)\fscx78\fscy78\t(0,140,\fscx100\fscy100)")
        self.text(t, u, x, y, "\n".join(lines), size, fill or s.accent, s.display, 8, fx)

    def dialogue(self, t, u, speaker, speech, faces, *, label=None, thought=False):
        """Map speaker IDs to mouth positions. Return the geometry for review."""
        s = self.style
        box = layout(s, speech, speaker, faces, label)
        x, y, w, h = box.x, box.y, box.w, box.h
        r, b = x+w, y+h
        top = bottom = left = right = ""
        if box.tip:
            tx, ty = box.tip
            a = clamp(tx+(-42 if tx > x+w/2 else 42), x+44, r-44)
            if thought:
                start = y if ty < y else b
                for j, rad in enumerate((5, 8, 11)):
                    px, py = round(tx+(a-tx)*j/3), round(ty+(start-ty)*j/3)
                    self.rect(t, u, px-rad, py-rad, 2*rad, 2*rad, s.paper, 6, stroke=2)
            elif y <= ty <= b:
                mid = clamp(ty+24, y+39, b-39)
                if tx < x:
                    left = f"{x} {mid+16} {tx} {ty} {x} {mid-16}"
                else:
                    right = f"{r} {mid-16} {tx} {ty} {r} {mid+16}"
            elif ty < y:
                top = f"{a-18} {y} {tx} {ty} {a+18} {y}"
            else:
                bottom = f"{a+18} {b} {tx} {ty} {a-18} {b}"
        path = (f"m {x+22} {y} l {top} {r-22} {y} b {r} {y} {r} {y} {r} {y+22} "
                f"l {right} {r} {b-22} b {r} {b} {r} {b} {r-22} {b} l {bottom} {x+22} {b} "
                f"b {x} {b} {x} {b} {x} {b-22} l {left} {x} {y+22} b {x} {y} {x} {y} {x+22} {y}")
        self.shape(t, u, path, s.paper, 6, rf"\shad4\4c{color(s.ink)}", 4)
        name = (label or speaker).upper()
        badge = measure(name, 23)+31
        self.rect(t, u, x+(w-badge)//2, y+9, badge, 30, s.accent, 7)
        self.text(t, u, x+w//2, y+24, name, 23, s.ink, s.font, 8)
        self.text(t, u, x+w//2, y+(h+32)//2+2, "\n".join(box.lines), s.size,
                  s.ink, s.font, 8, r"\i1" if thought else "")
        return box

    def speech(self, t, u, who, speech, right=True):
        # Legacy side-only placement. Prefer dialogue() with speaker coordinates.
        return self.dialogue(t, u, who, speech, {who: (916 if right else 364, 390)})

    def save(self, path: Path) -> None:
        path.write_text(HEADER + "\n".join(self.events) + "\n", encoding="utf-8")

    def sprite(self, path: Path, width=1280, height=720):
        """Render the first instant of a vector drawing as a transparent PNG."""
        if path.suffix.lower() != ".png" or not all(type(v) is int and v > 0 for v in (width, height)):
            raise ValueError("Expected a PNG path and positive integer dimensions")
        with TemporaryDirectory() as tmp:
            header = HEADER.replace("PlayResX: 1280", f"PlayResX: {width}")
            header = header.replace("PlayResY: 720", f"PlayResY: {height}")
            (Path(tmp) / "drawing.ass").write_text(header + "\n".join(self.events) + "\n", encoding="utf-8")
            subprocess.run([
                "ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "lavfi", "-i",
                f"color=black@0:s={width}x{height},format=rgba",
                "-vf", "ass=drawing.ass:alpha=1", "-frames:v", "1", "-update", "1",
                str(path.resolve())
            ], cwd=tmp, check=True)
