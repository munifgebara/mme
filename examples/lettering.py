"""Original lettering chart. No font files or book illustrations required."""

import json
from pathlib import Path

from mme.comic import GOLD, INK, PAPER, TEAL, Panel
from mme.lettering import Style
from mme.panels import View, spread
from examples.observatory import disc


def build(folder: Path, height=720):
    folder.mkdir(parents=True, exist_ok=True)
    views = []
    for i, (face, backdrop) in enumerate([(GOLD, "164458"), (TEAL, "8D403A")]):
        art = Panel(1000)
        art.rect(0, 1000, 0, 0, 800, 720, backdrop)
        for k in range(0, 880, 64):
            art.shape(0, 1000, f"m {k} 0 l {k+18} 0 400 320", INK)
        disc(art, 400, 535, 194, face, stroke=8)
        art.rect(0, 1000, 392, 94, 16, 110)
        disc(art, 400, 104, 22, PAPER, stroke=6)
        art.rect(0, 1000, 219, 180, 362, 227, face, stroke=8)
        art.rect(0, 1000, 242, 211, 316, 104)
        for x in (318, 482):
            disc(art, x, 262, 28, PAPER)
            disc(art, x+10-i*20, 262, 14, INK)
        art.rect(0, 1000, 348, 349, 104, 16)
        image = folder / f"bot{i}.png"
        art.sprite(image, 800, 720)
        views.append(View(image, (80, 0, 640)))

    style = Style(dots=.18)
    projections = spread(views, folder / "page.png", height=height, style=style)
    faces = {name: view.project(400, 357) for name, view in zip(("Lia", "Beto"), projections)}
    panel = Panel(3000, style)
    panel.frame()
    panel.caption(0, 3000, "Estação orbital")
    panel.dialogue(0, 1500, "Lia", "Você também ouviu esse barulho?", faces)
    panel.effect(600, 2400, 1124, 97, "CRÁ!", 61)
    panel.dialogue(1500, 3000, "Beto", "Será que foi a antena?", faces, thought=True)
    panel.save(folder / "speech.ass")
    script = folder / "chart.json"
    script.write_text(json.dumps(dict(version=1, fps=24, height=height, shots=[
        dict(image="page.png", overlay="speech.ass", end_ms=3000)
    ])), encoding="utf-8")
    return script


if __name__ == "__main__":
    for size in (720, 1080):
        print(build(Path(f"out/lettering-{size}"), size))
