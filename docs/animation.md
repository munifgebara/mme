# Layers and lettering

**English** · [Português do Brasil](animacao.md) · [Home](../README.md)

## Two self-contained examples

Run from the repository root with FFmpeg and FFprobe on your PATH. The layer renderer uses FFmpeg's `-/filter_complex` option to load a graph from disk. Tested with FFmpeg 9.0.1, libass and libx264. The examples create original vector drawings and need fresh output paths. To rerender existing scripts, run only the `mme` commands with new MP4 filenames.

```powershell
python -m examples.observatory
python -m mme out/observatory/demo.json -o out/observatory/sky.mp4
python -m mme out/observatory/demo.json --verify out/observatory/sky.mp4
python -m examples.lettering
python -m mme out/lettering-720/chart.json -o out/lettering-720/page.mp4
python -m mme out/lettering-1080/chart.json -o out/lettering-1080/page.mp4
```

In the [observatory](../examples/observatory.py), a telescope pivots at a fixed point on the moving roof. The city behind it moves at 23% of the roof's speed. The [lettering chart](../examples/lettering.py) compares Portuguese captions, speech, thoughts and sound effects at both output sizes.

## One moving part

Save this reduced example next to the generated observatory assets. For the complete assembly use the generated `demo.json`.

```json
{
  "version": 1,
  "height": 720,
  "fps": 24,
  "shots": [{
    "image": "sky.png",
    "end_ms": 4000,
    "camera": [{"frame": 0, "x": -84, "y": 0}, {"frame": 95, "x": 84, "y": 0}],
    "layers": [{
      "image": "scope.png",
      "depth": 3,
      "anchor": [0.4, 0.5],
      "parallax": 1,
      "start_frame": 0,
      "end_frame": 96,
      "keyframes": [
        {"frame": 0, "x": 640, "y": 365, "rotation": 3, "scale": 1},
        {"frame": 26, "x": 640, "y": 365, "rotation": -32, "ease": "hold"},
        {"frame": 48, "x": 640, "y": 365, "rotation": -32},
        {"frame": 95, "x": 640, "y": 365, "rotation": -19}
      ]
    }]
  }]
}
```

- Coordinates use a 1280 × 720 canvas. `height` selects 720 or 1080. All dimensions scale uniformly. The origin is at the top left. Positive y goes down.
- The backdrop keeps its own `zoom` and `focus`. All PNG layers appear above it, from lowest to highest integer `depth`. Ties follow input order. The ASS overlay appears last.
- `anchor` is the pivot in fractions of the PNG width and height. It defaults to the center. Each key sets that pivot's position, uniform scale (default 1) and clockwise angle in degrees (default 0). Use 360 for a full turn.
- Local frames start at zero. The visible interval includes the start and excludes the end. It defaults to the full shot. Keys must increase strictly inside this interval. Values hold before the first key and after the last.
- `ease` applies from a key to the next. Use `smooth` for cosine easing, `linear` for constant speed or `hold` for a pause followed by a step. The default is `smooth`.
- The optional `camera` track moves the PNG planes. Each plane subtracts the camera offset times its `parallax` factor, which defaults to 1. Set it to 0 for fixed instruments. Give connected parts identical camera factors and align their pivots.
- For generated art, `Panel.sprite(path, width, height)` rasterizes ASS shapes at time zero with transparency.

## Match speech to the correct speaker

This excerpt uses the two generated bot images in the lettering folder. Use `duo.png` as the shot image and `duo.ass` as the overlay. Times are local milliseconds.

```python
from pathlib import Path
from mme.comic import Panel
from mme.lettering import Style
from mme.panels import View, spread

style = Style(dots=0.12, size=35, margin=44)
left, right = spread(
    [View(Path("bot0.png"), (80, 0, 640)), View(Path("bot1.png"), (80, 0, 640))],
    Path("duo.png"), tilt=55, style=style
)
faces = {"Lia": left.project(400, 357), "Beto": right.project(400, 357)}
faces = {key: pt for key, pt in faces.items() if pt is not None}
p = Panel(3000, style)
p.frame()
p.caption(0, 3000, "Estação orbital")
p.dialogue(0, 1500, "Lia", "Você também ouviu esse barulho?", faces)
p.effect(600, 2400, 1124, 97, "CRÁ!", 61)
p.dialogue(1500, 3000, "Beto", "Será que foi a antena?", faces, thought=True)
p.save(Path("duo.ass"))
```

`View` takes the left edge, top edge and width of a portrait in source pixels. The height follows the panel aspect ratio. Leave enough source art on either side for the diagonal. `spread` accepts two or three views. A tilt of zero gives a vertical gutter. `Style.dots` controls halftone intensity from 0 to 1, applied before lettering.

Pass the visible mouth positions keyed by speaker ID. A projected point outside its panel returns `None` and should be omitted. For a moving close-up use `Camera.project` at the middle of the cue. A missing speaker gets a named box without a tail. Use `label` to change the printed name without changing the ID. For longer speeches use `split_speech` with the original word timestamps.

The layout estimates text widths. Review long lines when changing fonts. Examples request Arial, Impact and Consolas via the local font renderer. No fonts are bundled. The installed fonts and their licenses belong to their respective providers.
