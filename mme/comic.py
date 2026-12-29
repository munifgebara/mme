"""Objetos de quadrinhos com tempos locais em milissegundos, para o filtro ASS."""

import textwrap
from pathlib import Path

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
    def __init__(self, duration: int):
        self.duration = duration
        self.events = []

    def add(self, t, u, layer, tags, content):
        start, end = clock(t), clock(min(u, self.duration))
        if end != start and u > max(0, t) and t < self.duration:
            line = f"Dialogue: {layer},{start},{end},Ink,,0,0,0,,"
            self.events.append(line + "{" + tags + "}" + content)

    def shape(self, t, u, path, fill=INK, layer=1, fx="", stroke=0):
        tags = rf"\an7\pos(0,0)\p1\bord{stroke}\3c{color(INK)}\c{color(fill)}{fx}"
        self.add(t, u, layer, tags, path)

    def rect(self, t, u, x, y, w, h, fill=INK, layer=1, fx="", stroke=0):
        path = f"m {x} {y} l {x+w} {y} {x+w} {y+h} {x} {y+h}"
        self.shape(t, u, path, fill, layer, fx, stroke)

    def text(self, t, u, x, y, text, size, fill=PAPER, font="Arial", layer=5, fx="", align=5):
        clean = text.replace("\\", " ").replace("{", "(").replace("}", ")").replace("\n", r"\N")
        tags = rf"\an{align}\pos({x},{y})\fn{font}\fs{size}\c{color(fill)}{fx}"
        self.add(t, u, layer, tags, clean)

    def frame(self):
        for thickness, fill in [(16, INK), (9, PAPER)]:
            for x, y, w, h in [(0, 0, 1280, thickness), (0, 720-thickness, 1280, thickness),
                               (0, 0, thickness, 720), (1280-thickness, 0, thickness, 720)]:
                self.rect(0, self.duration, x, y, w, h, fill, 10 + (fill == PAPER))

    def caption(self, t, u, text, x=54, y=54, fill=GOLD):
        width = 46 + sum(10 if c in " I.," else 27 if c in "MW" else 19 for c in text.upper())
        self.rect(t, u, x+7, y+7, width, 54)
        self.rect(t, u, x, y, width, 54, fill, 3, stroke=3)
        self.text(t, u, x+width//2, y+27, text.upper(), 31, INK, fx=r"\i1")

    def speech(self, t, u, who, speech, right=True):
        # Cartucho com cauda e nome, inclusive para falas fora de quadro.
        lines = textwrap.wrap(speech, width=39, break_long_words=False)
        size = 34 if max(map(len, lines)) < 34 else 31
        width = max(340, 66 + max(map(len, lines)) * (18 if size == 34 else 16))
        h = 47 + len(lines) * (size+3)
        x, y = (1217-width if right else 63), 641-h
        r = x + width
        a = x+79 if right else r-79
        sign = -1 if right else 1
        path = (f"m {x} {y} l {a-19} {y} {a+sign*44} {y-42} {a+20} {y} "
                f"{r} {y} {r-12} {y+h} {x-12} {y+h}")
        self.shape(t, u, path, PAPER, 6, "", 5)
        self.text(t, u, x+width//2-5, y+h//2+2, "\n".join(lines), size, INK,
                  "Comic Sans MS", 7, "")
        name_x = r-165 if right else x+16
        self.rect(t, u, name_x, y-24, 144, 39, GOLD, 7, stroke=3)
        self.text(t, u, name_x+72, y-5, who.upper(), 26, INK, layer=8, fx=r"\i1")

    def save(self, path: Path) -> None:
        path.write_text(HEADER + "\n".join(self.events) + "\n", encoding="utf-8")
