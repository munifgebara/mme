"""Adapt aligned narration to the classic panel and timeline renderer."""
from collections import defaultdict
from pathlib import Path
import json
import re

from .serial import validate_blocks


def read_aligned(path, duration):
    """Validate all scene boundaries and attach word times to the right turn."""
    data = json.loads(Path(path).read_bytes())
    rows, _ = validate_blocks(data["blocos"], duration)
    words = defaultdict(list)
    ids = {row["id"] for row in rows}
    if len(ids) != len(rows):
        raise ValueError("Duplicate block ID")
    for item in data.get("palavras", []):
        if item["id"] not in ids:
            raise ValueError("Word outside known speech blocks")
        words[item["id"]].append(item)
    return [dict(row, words=sorted(words[row["id"]], key=lambda w: w["fim_ms"]))
            for row in rows]


# Portuguese words that belong with the word after them.
CONNECTORS = frozenset("""a à ao aos as às até com como cada cujo cuja da das de do dos e em
entre essa esse esta este eu mais mas me meu minha muito na nas não nem no nos num numa o os ou
para pela pelas pelo pelos per por porque pra quando que se sem seu seus sob sobre sua suas
um uma umas uns""".split())


def _phrase_break(tokens, i, j, limit):
    """Without punctuation, balance the last two cues and never end on a connector."""
    offset, stop = tokens[i].start(), tokens[-1].end()
    ends = [k for k in range(i+1, j+1) if tokens[k-1].end()-offset >= limit*.3
            and tokens[k-1].group().casefold() not in CONNECTORS]
    if stop-offset <= limit*2:
        closing = [k for k in ends if stop-tokens[k].start() <= limit]
        if closing:
            half = (stop-offset)/2
            return min(closing, key=lambda k: abs(tokens[k-1].end()-offset-half))
    return ends[-1] if ends else j


def split_cues(row, limit=72, minimum=270):
    """Prefer punctuation and use the last spoken word to time each cut."""
    a, b = row["inicio_ms"], row["fim_ms"]
    text = " ".join(row["texto"].split())
    if not text or limit < 1 or minimum < 1 or b <= a:
        raise ValueError("Invalid caption or interval")
    tokens = list(re.finditer(r"\S+", text))
    words = row.get("words", [])
    start = a
    i = 0
    while i < len(tokens):
        offset = tokens[i].start()
        j = i + 1
        while j < len(tokens) and tokens[j].end()-offset <= limit:
            j += 1
        if j < len(tokens):
            candidates = [k for k in range(i+1, j+1)
                          if tokens[k-1].end()-offset >= limit*.52
                          and tokens[k-1].group()[-1] in ".,!?;:"]
            j = candidates[-1] if candidates else _phrase_break(tokens, i, j, limit)
        end = b
        if j < len(tokens) and b-start >= minimum*2:
            index = round(j*len(words)/len(tokens))-1
            cut = words[index]["fim_ms"] if 0 <= index < len(words) else None
            if cut is None or not start+minimum <= cut <= b-minimum:
                cut = a + round((b-a)*tokens[j-1].end()/len(text))
            end = max(start+minimum, min(cut, b-minimum))
        else:
            j = len(tokens)
        yield start, end, text[offset:tokens[j-1].end()]
        i, start = j, end


def classic_script(shots, audio, subtitles, duration, fps=24):
    """Return a version-one script with the last cut on the audio clock."""
    if not shots or duration <= 0 or fps < 1 or fps > 60:
        raise ValueError("Expected shots, a positive duration and 1–60 fps")
    items = [dict(shot) for shot in shots]
    items[-1]["end_ms"] = duration
    last = 0
    for shot in items:
        frame = (shot["end_ms"]*fps+500)//1000
        if frame <= last:
            raise ValueError("A shot has no frames")
        last = frame
    return dict(version=1, height=720, fps=fps, shots=items,
                audio=str(audio), subtitles=str(subtitles))
