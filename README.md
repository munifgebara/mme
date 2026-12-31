# Monlevade Motion Engine

**English** · [Português do Brasil](README.pt-BR.md)

Turn illustrated panels and a recorded narration into a motion comic. Set the cuts, camera movements and overlays in a JSON script. Python schedules the shots and FFmpeg renders them locally, then adds a continuous soundtrack and optional subtitles.

[Watch the 15-second sample with audio](https://raw.githubusercontent.com/munifgebara/mme/main/docs/amostra.mp4) · [Pilot production notes](docs/pilot.md) · [Roadmap](https://github.com/munifgebara/mme/issues)

In *Erros e acertos*, Zero takes his hand off the mouse. Dots begin to appear on a map of Maringá. This excerpt from *O Mistério da Rua Monlevade* by Munif Gebara Junior uses an opening sequence created in C# and imported into the Python engine. Only the sample is public.

[Render a series from aligned audio](docs/serial.md) with the optional Python renderer. It adds speaker portraits, in-frame captions and scene navigation.

## Keep the original panel layout

For ongoing episodes use the original local renderer at 1280 × 720 and 24 fps. Import an already narrated chapter with `mme.aligned.read_aligned(path, duration_ms)`. Each row includes the words attached to its block ID. Use `split_cues(row, limit=54)` for speech or `split_cues(row, limit=83)` for narration. These yield absolute millisecond intervals and text. Subtract the shot start for the ASS panel only. Match balloon anchors by speaker ID and use a named caption when no anchor is available.

Build the usual shots with `Panel`, then write `classic_script(shots, audio, subtitles, duration_ms)` as JSON next to the files it references. The last cut follows the audio, including trailing silence. Render with `python -m mme episode.json -o out/episode.mp4 -j 2` and check with `python -m mme episode.json --verify out/episode.mp4`. The automatic encoder probe falls back to the CPU when NVENC cannot start. Audio generation is separate. This workflow needs no optional Python packages for rendering.

Use `python -m mme episode.json --verify out/episode.mp4 --json` for a technical report with dimensions, codec, frame and scene counts, timing drift and measured audio levels. This emits no local paths or dialogue.

Before delivery, add `--decode` to `--verify` to decode every video frame and the expected audio. This catches damaged packets even when stream metadata looks correct.

`split_cues` breaks at punctuation first. Otherwise it keeps Portuguese connectors such as “da” and “uma” with the next word. `Panel.narration(start, end, text)` draws a low caption sized to its text, which leaves more of the artwork visible than a full-width box.

### Reuse stills without looking static

`mme.variety.schedule(count, images, hold=3)` keeps story order and cuts away after a few shots. `beats(rows, split)` groups cues into shots of up to 8 s, so a long narration block gets more than one picture. `framings(shots)` picks the zoom, focus and pan, compares each framing with the last ones used for that image and keeps the camera still during speech. `repetition(script_shots)` reports the longest hold on one image and the cuts that barely change the picture. Set `length` in ms on each shot to give every zoom the same pace. Set `limit` when its file is too small for close-ups. Project speaker anchors with the chosen zoom and focus before placing balloons.

### Find missing artwork

List empty scenes, long scenes with too few images and files smaller than 1280 × 720. Name the images `Cxx-Syy-zz` followed by any description.

```powershell
python -m mme.inventory local/C03/linha_do_tempo.json local/C03/art --chapter 3 --every 90
```

`--every` sets the desired seconds per image. Pass `--duration-ms` to include trailing silence and `--json` for machine-readable output, which includes file names.

### Deliver a local series

Keep the approved MP4 files and playlist in one directory. Supply the intended order explicitly and use a new name for each export.

```python
from mme.collection import checksums, playlist

rows = [("out/01.mp4", "01 · Opening", 12000), ("out/02.mp4", "02 · Return", 15420)]
playlist(rows, "out/episodes.m3u8")
checksums([row[0] for row in rows], "out/SHA256SUMS")
```

Durations are in milliseconds. Use `sha256sum -c SHA256SUMS` inside the copied folder to verify file integrity.

## Render a four-second demo

Run these commands from the repository root with Python 3.11 or later, FFmpeg with libx264 and libass, and FFprobe on your PATH. The engine uses the Python standard library and runs without an API key.

```powershell
ffmpeg -v error -f lavfi -i testsrc2=size=1280x720 -frames:v 1 -update 1 examples/chart.png
python -m mme examples/demo.json
python -m mme examples/demo.json -o out/demo.mp4
python -m mme examples/demo.json --verify out/demo.mp4
python -m unittest discover -s tests -v
```

The commands create a test image, validate the script, render two shots, verify the 96 video frames and run the test suite. Use a fresh output filename on subsequent runs. Add `-j 4` to the render command to process up to four shots at once.

## Write a script

```json
{
  "version": 1,
  "fps": 12,
  "audio": "voice.wav",
  "subtitles": "captions.srt",
  "shots": [
    {"image": "opening.mp4", "end_ms": 3000},
    {"image": "scene.jpg", "end_ms": 8000, "focus": [0.35, 0.4],
     "zoom": [1.0, 1.65], "overlay": "speech.ass"}
  ]
}
```

Paths may be absolute or relative to the script. Use trusted local files. The default output is a 1280 × 720 H.264 MP4 with yuv420p pixel format. Set `height` to 1080 for 1920 × 1080.

| Field | Meaning |
| --- | --- |
| `version` | Use `1`. |
| `fps` | Integer between 1 and 60. Defaults to 24. |
| `shots` | One or more consecutive shots. The first starts at zero. |
| `image` | JPG, PNG or MP4. The engine center-crops to fill 16:9. MP4 input starts at frame zero, ignores audio and holds the last frame if needed. |
| `end_ms` | Absolute end time in milliseconds, exclusive. Each cut rounds to the nearest frame and must advance by at least one frame. |
| `zoom` | For stills, start and end factors between 1 and 10. Defaults to `[1, 1]`. The camera moves at constant speed until the cut. Fractional coordinates keep slow zooms steady. |
| `focus_end` | Optional final center. The camera pans from `focus` at constant speed, together with the zoom. It needs a zoom above 1. |
| `focus` | Desired center after cropping, clamped to the image edges. Both coordinates range from 0 to 1. Defaults to `[0.5, 0.5]`. |
| `parallax` | Optional depth movement for a prepared still. See [animation](docs/animation.md#give-depth-to-a-single-still). |
| `overlay` | Optional ASS file with shot-relative times. Text and shapes are burned into the video. |
| `audio` | Optional WAV, MP3, FLAC or M4A. The engine encodes AAC and trims or pads with silence to the last cut. |
| `subtitles` | Optional UTF-8 SRT file, embedded as a selectable Portuguese track. |
| `subtitle_offset_ms` | Optional signed integer. Positive values delay all subtitles. The default is zero. |

## Animate a scene

[Layers, parallax, diagonal panels and lettering](docs/animation.md) explains the optional `layers` and `camera` tracks. Run the synthetic observatory and speech examples without any private assets. Use FFmpeg with `-/filter_complex` support for layers.

## Add a speech balloon

Run this code where you want to save the overlay, with `mme` on your Python path. The pilot used Arial, Comic Sans MS, Impact and Consolas on Windows. Fonts affect text placement.

```python
from pathlib import Path
from mme.comic import Panel

panel = Panel(5000)
panel.frame()
panel.caption(0, 1800, "In the workshop")
panel.dialogue(1900, 4900, "Lia", "Did you hear that?", {"Lia": (420, 290)})
panel.save(Path("speech.ass"))
```

## Mix and verify audio

Prepare aligned tracks starting at time zero. Add leading silence to place effects later. The first track sets the duration. Each number is a gain in dB. The mixer checks the floating-point peak before writing a 48 kHz PCM16 WAV and rejects peaks at or above 0 dBFS. Use a new filename and set `audio` to `mix.wav` in the script.

```python
from pathlib import Path
from mme.sync import mix_audio

peak = mix_audio([
    (Path("voice.wav"), -1),
    (Path("room.wav"), -12),
    (Path("effects.wav"), -6),
], Path("mix.wav"))
print(f"{peak:.2f} dBFS")
```

To adjust a single cue, edit its timestamps in the SRT. The parser reports the first empty, malformed, reversed or overlapping cue. The adjusted cues must fit inside the video.

Run `python -m mme script.json --verify movie.mp4` to compare video timestamps, audio boundaries and subtitle intervals against the script using FFprobe. It fails if the timing error exceeds one frame. This checks container timing. Review the voice and lip movements by ear and eye.

## Modules and cache

| Module | Responsibility |
| --- | --- |
| `mme.timeline` | Validate input paths and convert absolute cuts to frame counts |
| `mme.comic` | Draw borders, captions, speech balloons and shapes in ASS |
| `mme.layers` | Animate transparent overlays, pivots and camera parallax |
| `mme.depth` and `mme.parallax` | Split one still into depth planes and slide them (optional `depth` extra) |
| `mme.panels` and `mme.lettering` | Compose panel crops and bind dialogue to speakers |
| `mme.poses` | Project facial landmarks and draw eye and mouth poses |
| `mme.sync` | Read SRT, mix audio and verify MP4 timing |
| `mme.render` | Render shots in parallel, cache segments and assemble the episode |

The engine still needs shot direction and facial landmarks. Script validation checks paths and extensions. FFmpeg decodes the media during rendering.

The `.mme-cache` directory sits beside the output file. Image and layer content, keyframes, overlays and encoding options identify each segment. Changing only the audio reuses the rendered shots. Use a new output directory after updating fonts or FFmpeg.

Keep private scripts, illustrations and recordings under `local/`, which Git ignores. Use `out/` for renders. Review staged files before publishing. The only public media file is `docs/amostra.mp4`.

## Previews and encoding

Run `python -m mme examples/demo.json --preview -o out/preview.mp4` for a 640 × 360 copy with the original frame count, cuts and audio. The CLI probes NVENC by encoding two frames. Use `--encoder libx264` to force CPU encoding or `--encoder h264_nvenc` to require compatible hardware and drivers. Only encoding is accelerated. The Python render function defaults to libx264.

Run `python -m examples.benchmark` after creating the demo chart above. To measure a local script, run `python -m examples.benchmark local/script.json --shots 6 --cache`. Omit `--shots` for the whole script. The benchmark clips subtitles at the last selected frame and uses temporary files.

Each resolution and encoder starts with an empty cache and one worker. With `--cache`, the benchmark repeats the render unchanged, then adds a temporary caption to one middle shot. Each JSON line reports new segments, elapsed seconds, peak RSS for the largest FFmpeg process (KiB when available), output bytes and timing drift. Timing includes assembly and encoder startup but excludes verification. NVENC is included only when a real encoding probe succeeds.

## Dialogue levels

Use isolated mono PCM16 speech before adding effects. Supply ordered, non-overlapping intervals in milliseconds. Review reliable neutral lines by speaker before choosing a baseline. Each adjustment is relative, so quiet and emphatic lines retain their dynamics.

```python
from pathlib import Path
from mme.dialogue import Line, balance, measure, check_mix

voice = Path("voice.wav")
lines = [Line(0, 900, "A", "lab"), Line(950, 2100, "B", "lab", "whisper", -0.5)]
print([measure(voice, line) for line in lines])
balance(voice, Path("balanced.wav"), lines, {"A": -2}, {"whisper": 0.5})
# After mixing and rendering, run check_mix(Path("episode.mp4")).
```

A measurement includes LUFS, true peak in dBTP and an unreliable flag for silence or samples below 400 ms. Gain ramps default to 12 ms. Check the encoded mix for intersample peaks before release.
