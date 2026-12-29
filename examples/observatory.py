"""Build a four-second parallax and pivot demo using only original vector shapes."""

import json
from pathlib import Path
import random

from mme.comic import GOLD, INK, PAPER, TEAL, Panel
from mme.lettering import Style


def disc(p, x, y, radius, fill, layer=1, stroke=0):
    a = round(radius * .552285)
    path = (f"m {x-radius} {y} b {x-radius} {y-a} {x-a} {y-radius} {x} {y-radius} "
            f"b {x+a} {y-radius} {x+radius} {y-a} {x+radius} {y} "
            f"b {x+radius} {y+a} {x+a} {y+radius} {x} {y+radius} "
            f"b {x-a} {y+radius} {x-radius} {y+a} {x-radius} {y}")
    p.shape(0, 1000, path, fill, layer, stroke=stroke)


def draw(folder):
    rng = random.Random(72)
    p = Panel(1000)
    for i in range(24):
        p.rect(0, 1000, 0, i*30, 1280, 30, f"{12+i:02X}{25+4*i:02X}{54+4*i:02X}")
    for _ in range(110):
        disc(p, rng.randrange(1280), rng.randrange(530), rng.choice([1, 2, 3]), PAPER)
    disc(p, 1008, 151, 81, PAPER)
    disc(p, 1037, 136, 69, "152F57")
    p.sprite(folder / "sky.png")

    p = Panel(1000)
    for x in range(0, 1500, 60):
        h = rng.randrange(95, 360)
        p.rect(0, 1000, x, 400-h, 61, h, "17354A")
        for y in range(420-h, 392, 24):
            for col in range(3):
                if rng.random() < .32:
                    p.rect(0, 1000, x+8+col*16, y, 7, 10, rng.choice([TEAL, GOLD]))
    p.sprite(folder / "city.png", 1500, 400)

    p = Panel(1000)
    p.rect(0, 1000, 0, 330, 1700, 70)
    for i in range(16):
        p.rect(0, 1000, 25+114*i, 262, 10, 70)
    p.rect(0, 1000, 0, 252, 1700, 12)
    p.rect(0, 1000, 0, 252, 1700, 3, TEAL)
    p.shape(0, 1000, "m 817 35 l 866 35 931 339 903 339 845 105 788 339 758 339", INK)
    p.rect(0, 1000, 821, 41, 39, 291, INK)
    p.sprite(folder / "roof.png", 1700, 400)

    p = Panel(1000)
    p.rect(0, 1000, 14, 89, 128, 45, TEAL, stroke=5)
    p.rect(0, 1000, 94, 58, 464, 105, PAPER, stroke=6)
    p.rect(0, 1000, 99, 121, 455, 36, "8DA7BA")
    p.rect(0, 1000, 492, 39, 91, 143, GOLD, stroke=6)
    p.rect(0, 1000, 551, 40, 16, 141, INK)
    p.rect(0, 1000, 120, 59, 18, 103, INK)
    disc(p, 240, 110, 56, INK)
    disc(p, 240, 110, 42, TEAL)
    disc(p, 240, 110, 19, INK)
    p.sprite(folder / "scope.png", 600, 220)


def build(folder: Path, height=720):
    folder.mkdir(parents=True, exist_ok=True)
    draw(folder)
    title = Panel(4000, Style(accent=TEAL))
    title.frame()
    title.caption(0, 1900, "Observatório")
    title.dialogue(1900, 4000, "Lia", "A lua está ali!", {})
    title.effect(860, 1510, 380, 240, "CLIC!")
    title.save(folder / "ink.ass")
    # The roof support at x=840 and the telescope hinge move together.
    layers = [
        dict(image="scope.png", depth=3, parallax=1, anchor=[.4, .5],
             keyframes=[dict(frame=i, x=640, y=365, rotation=a, ease=e)
                        for i, a, e in [(0, 3, "smooth"), (26, -32, "hold"),
                                        (48, -32, "smooth"), (95, -19, "hold")]]),
        dict(image="city.png", depth=1, parallax=.23, anchor=[0, 0],
             keyframes=[dict(frame=0, x=-110, y=320)]),
        dict(image="roof.png", depth=2, parallax=1, anchor=[0, 0],
             keyframes=[dict(frame=0, x=-200, y=320)])
    ]
    script = dict(version=1, fps=24, height=height, shots=[
        dict(image="sky.png", overlay="ink.ass", end_ms=4000, layers=layers,
             camera=[dict(frame=0, x=-84, y=0), dict(frame=95, x=84, y=0)])
    ])
    path = folder / "demo.json"
    path.write_text(json.dumps(script, indent=2), encoding="utf-8")
    return path


if __name__ == "__main__":
    print(build(Path("out/observatory")))
