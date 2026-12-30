# Render a series from aligned audio

[Engine](../README.md) · [Português do Brasil](serial.pt-BR.md)

Use this optional Python API for a Portuguese motion comic. It reads a finished MP3 and local artwork. It makes no speech or image generation calls. The page has a Monlevade masthead and a Portuguese chapter card. The classic JSON CLI remains independent.

With Python 3.11+, FFmpeg (libx264, AAC, mov_text) and FFprobe on PATH, run `python -m pip install -e ".[serial]"` from the repository root. Provide a TrueType font with accented letters.

## Prepare a chapter

For a 30-second example, put the following files together in a folder named `C01`.

- `C01.mp3` holds the entire narration, including pauses. Its stem must match the folder name.
- `fonte.json` contains `{"duracao_ms": 30000}`. Set this to the actual duration. Decoded audio must match within 50 ms.
- `legendas.srt` holds short UTF-8 cues on the MP3 clock. Avoid overlaps and keep each cue within a single speaker's turn.
- `linha_do_tempo.json` defines the ordered speech blocks in integer milliseconds. Scene IDs start at one or higher and cannot decrease.

```json
{"blocos": [
  {"inicio_ms": 0, "fim_ms": 9300, "cena": 1, "personagem": "NARRADOR", "voz": "reader1"},
  {"inicio_ms": 9600, "fim_ms": 30000, "cena": 2, "personagem": "LIA", "voz": "reader2"}
]}
```

Provide your own images and font at the paths below. Give every scene at least one illustration. Use an explicit fallback for missing art.

```python
from pathlib import Path
from mme.serial import encode

record = encode(
    folder=Path("C01"), output=Path("out/C01.mp4"),
    images={"street": "art/street.jpg", "room": "art/room.jpg"},
    artwork={1: ["street"], 2: ["room", "street"]},
    portraits={"LIA": ("room", (.35, .45), .52)},
    font="art/DejaVuSans-Bold.ttf", levels={"reader2": -2.0},
    number=1, title="Um encontro", fps=12,
    focus={"room": [(.35, .45), (.65, .42)]},
)
print(record)
```

- Image keys identify files. The renderer cycles through the scene list in shots of about ten seconds. Focus coordinates are fractions of the source measured from the top left.
- Each portrait specifies an image key, a normalized center and a crop fraction in (0, 1]. Use the exact speaker label as the key. Unmapped speakers keep their name and show a scene detail. The largest time overlap assigns each subtitle to a speaker.
- Voice gains use the voice ID and range from −12 to +12 dB. The default is 0 dB. Check the mix by ear before release.
- For optional comparisons, pass `boards={2: {"photos": [("room", (.4, .5)), ("street", (.5, .5))], "points": [((110, 75), (450, 90))]}}`. Coordinates are pixels on the 708 × 396 panel. Comparisons appear on shots whose zero-based index modulo three equals one, if the matching scene has a board.

## Run and resume

Call `encode` once per chapter with a unique output path. Use `notify(frame, total)` for progress every minute of video and `preview(frame, rgb, fps)` to sample frames. The output is 960 × 540 H.264 with mono AAC, scene markers, visible lettering and a separate Portuguese subtitle track disabled by default.

The encoder checks frame count and times, audio bounds, subtitle times and scene count before publishing. The permitted timing error is one frame. Keep the adjacent `.verified.json` file. Calling again with matching settings, source content, renderer and output size returns the saved report. This check does not detect same-size corruption. Use a new destination when inputs change or a marker is missing. An interrupted chapter starts over.

Run `python -m unittest discover -s tests -p test_serial.py` to test the scheduler and a two-second render. The latter requires the optional packages, MP3 encoding and a font. Set `MME_FONT` if needed.
