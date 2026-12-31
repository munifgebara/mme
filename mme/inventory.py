"""Find scenes that need artwork, more artwork or a larger source file."""
import argparse
import json
import math
import re
import subprocess
from pathlib import Path

from .aligned import read_aligned

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
NAME = re.compile(r"C(\d+)-S(\d+)-(\d+)(?!\d)", re.IGNORECASE)


def artwork(folder, chapter):
    """Map scene numbers to the chapter's images, ordered by panel number."""
    found = {}
    for path in Path(folder).iterdir():
        match = NAME.match(path.name)
        if (match and int(match[1]) == chapter and path.is_file()
                and path.suffix.lower() in EXTENSIONS):
            found.setdefault(int(match[2]), []).append((int(match[3]), path.name, path))
    return {scene: [item[2] for item in sorted(items)] for scene, items in sorted(found.items())}


def image_size(path):
    """Read the first image frame's dimensions with FFprobe."""
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height", "-of", "json", str(path)])
    stream = json.loads(out)["streams"][0]
    return stream["width"], stream["height"]


def inventory(rows, duration, images, every_ms=90000, size=None, minimum=(1280, 720)):
    """Return one record per scene. Scenes share the chapter without gaps."""
    if not rows or every_ms < 1 or duration < rows[-1]["fim_ms"]:
        raise ValueError("Expected speech, its full duration and a positive interval")
    starts = {}
    for row in rows:
        starts.setdefault(row["cena"], row["inicio_ms"])
    unknown = set(images)-set(starts)
    if unknown:
        raise ValueError(f"Artwork for unknown scenes: {sorted(unknown)}")
    bounds = [0, *list(starts.values())[1:], duration]
    records = []
    for scene, start, end in zip(starts, bounds, bounds[1:]):
        files = images.get(scene, [])
        wanted = max(1, math.ceil((end-start)/every_ms))
        small = []
        if size:
            for path in files:
                width, height = size(path)
                if width < minimum[0] or height < minimum[1]:
                    small.append(Path(path).name)
        records.append(dict(scene=scene, start_ms=start, end_ms=end, images=len(files),
                            wanted=wanted, missing=max(0, wanted-len(files)), small=small))
    return records


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m mme.inventory", description=__doc__)
    parser.add_argument("timeline", type=Path, help="aligned narration JSON")
    parser.add_argument("artwork", type=Path, help="chapter folder with Cxx-Syy-zz images")
    parser.add_argument("--chapter", type=int, required=True)
    parser.add_argument("--duration-ms", type=int, help="defaults to the end of the last block")
    parser.add_argument("--every", type=float, default=90, help="seconds per image")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        duration = args.duration_ms
        if duration is None:
            duration = json.loads(args.timeline.read_bytes())["blocos"][-1]["fim_ms"]
        records = inventory(read_aligned(args.timeline, duration), duration,
                            artwork(args.artwork, args.chapter), round(args.every*1000),
                            size=image_size)
    except (OSError, ValueError, KeyError, IndexError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(records, ensure_ascii=False))
        return
    for r in records:
        print(f"S{r['scene']:02}  {(r['end_ms']-r['start_ms'])/1000:7.1f} s  "
              f"{r['images']} of {r['wanted']} images  {len(r['small'])} small")
    print(f"{sum(not r['images'] for r in records)} empty scenes | "
          f"{sum(r['missing'] for r in records)} images to add | "
          f"{sum(len(r['small']) for r in records)} small images")


if __name__ == "__main__":
    main()
