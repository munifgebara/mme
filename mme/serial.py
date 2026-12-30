"""Build a motion comic from an aligned audiobook and indexed illustrations.

The scheduler and validation helpers have no third-party dependencies.
"""
import json
from pathlib import Path


def chapter(folder):
    folder = Path(folder)
    meta = json.loads((folder / "fonte.json").read_bytes())
    data = json.loads((folder / "linha_do_tempo.json").read_bytes())
    return validate_blocks(data["blocos"], meta["duracao_ms"])


def validate_blocks(rows, duration):
    if not rows or type(duration) is not int or duration < 1:
        raise ValueError("Missing chapter duration or speech")
    last = scene = 0
    for row in rows:
        a, b, number = row["inicio_ms"], row["fim_ms"], row["cena"]
        if not all(type(v) is int for v in (a, b, number)):
            raise ValueError("Expected integer milliseconds and scene IDs")
        if not (last <= a < b <= duration and number >= max(1, scene)):
            raise ValueError(f"Invalid block at {a} ms")
        if not row["personagem"].strip():
            raise ValueError("Missing speaker")
        last, scene = b, number
    return rows, duration


def speakers(rows, cues):
    """Match sorted subtitle intervals by overlap, even at split dialogues."""
    i = 0
    for a, b, words in cues:
        while i < len(rows) and rows[i]["fim_ms"] <= a:
            i += 1
        who, best, j = None, 0, i
        while j < len(rows) and rows[j]["inicio_ms"] < b:
            row = rows[j]
            overlap = min(b, row["fim_ms"]) - max(a, row["inicio_ms"])
            if overlap > best:
                who, best = row["personagem"], overlap
            j += 1
        yield a, b, words, who


def shot_list(rows, duration, artwork, seconds=10):
    """Return (start, end, scene, image, serial) tuples with gapless coverage."""
    if seconds <= 0:
        raise ValueError("Shot length must be positive")
    starts = {}
    for item in rows:
        starts.setdefault(item["cena"], item["inicio_ms"])
    bounds = [0, *list(starts.values())[1:], duration]
    shots = []
    for scene, a, b in zip(starts, bounds, bounds[1:]):
        images = artwork.get(scene)
        if not images:
            raise ValueError(f"No artwork or explicit fallback for scene {scene}")
        count = max(1, round((b-a) / (1000*seconds)))
        edges = [a + round((b-a)*j/count) for j in range(count+1)]
        for j in range(count):
            shots.append((edges[j], edges[j+1], scene, images[j % len(images)], len(shots)))
    return shots


def ease(t):
    t = min(1.0, max(0.0, t))
    return t*t*(3-2*t)


def camera(src, dst, focus, phase, reverse=False, zoom=.105):
    """Inverse affine transform, keeping the focus fixed during a push-in."""
    w, h = src
    dw, dh = dst
    if not all(0 <= v <= 1 for v in focus) or zoom < 0:
        raise ValueError("Invalid camera")
    progress = ease(1-phase if reverse else phase)
    scale = min(w/dw, h/dh) / (1 + zoom*progress)
    return scale, (w-dw*scale)*focus[0], (h-dh*scale)*focus[1]


def fit(text, width, measure, largest=29, smallest=17):
    """Choose the largest readable font, then the most balanced line break."""
    words = text.split()
    if not words:
        raise ValueError("Empty cue")
    for size in range(largest, smallest-1, -1):
        line = " ".join(words)
        if measure(line, size) <= width:
            return size, [line]
        # Advance to the first split near the middle in measured pixels.
        lo, hi = 1, len(words)-1
        best = None
        while lo <= hi:
            mid = (lo+hi)//2
            lines = [" ".join(words[:mid]), " ".join(words[mid:])]
            left, right = [measure(x, size) for x in lines]
            if max(left, right) <= width:
                best = min(best or (width+1, []), (abs(left-right), lines))
            if left < right:
                lo = mid+1
            else:
                hi = mid-1
        if best:
            return size, best[1]
    raise ValueError(f"Caption is too wide: {text!r}")


def portrait_box(source, target, point, fraction):
    """Frame a portrait without stretching, shifting the crop at an edge."""
    w, h = source
    tw, th = target
    x, y = point
    if not (0 <= x <= 1 and 0 <= y <= 1 and 0 < fraction <= 1):
        raise ValueError("Invalid portrait coordinates")
    scale = min(w/tw, h/th)*fraction
    cw, ch = max(1, round(tw*scale)), max(1, round(th*scale))
    l = min(w-cw, max(0, round(x*w-cw/2)))
    t = min(h-ch, max(0, round(y*h-ch/2)))
    return l, t, l+cw, t+ch


def portrait_for(speaker, portraits):
    return portraits.get(speaker) if speaker else None


def gain_spans(rows, levels, rate):
    for row in rows:
        db = float(levels.get(row["voz"], 0))
        if not -12 <= db <= 12:
            raise ValueError("Unsafe gain")
        yield (round(row["inicio_ms"]*rate/1000),
               round(row["fim_ms"]*rate/1000), 10**(db/20))


def mix_voice(samples, rows, levels, rate):
    """Apply a constant trim per voice with 5 ms ramps at block edges."""
    import numpy as np
    for start, stop, gain in gain_spans(rows, levels, rate):
        part = samples[start:stop]
        n = min(len(part)//2, round(.005*rate))
        if n:
            fade = np.linspace(1, gain, n, dtype=np.float32)
            part[:n] *= fade
            part[-n:] *= fade[::-1]
            part[n:-n] *= gain
        else:
            part *= gain
    peak = max(float(samples.max()), -float(samples.min()))
    if peak > .88:
        samples *= .88/peak
    return samples


def opener(ms, duration, hold=4200):
    """Return card opacity and slide distance in design pixels."""
    stop = min(hold, duration)
    if not 0 <= ms < stop:
        return 0, 0
    return round(255*ease((stop-ms)/400)), round(36*(1-ease(ms/500)))


def draw_opener(canvas, card, ms, duration):
    alpha, shift = opener(ms, duration)
    if alpha:
        import cv2
        x, y = 30, 252+shift
        area = canvas[y:y+card.shape[0], x:x+card.shape[1]]
        cv2.addWeighted(area, 1-alpha/255, card, alpha/255, 0, dst=area)


def blend_weight(elapsed, previous, current, span=420):
    if previous is None or previous == current or elapsed >= span:
        return 1.0
    return ease(elapsed/span)


def dissolve(view, last_frame, elapsed, previous, current):
    amount = blend_weight(elapsed, previous, current)
    if amount < 1 and last_frame is not None:
        import cv2
        cv2.addWeighted(last_frame, 1-amount, view, amount, 0, dst=view)


def meter_window(values, center, radius=8):
    return [values[i] if 0 <= i < len(values) else 0
            for i in range(center-radius, center+radius+1)]


def waveform(samples, rate, fps):
    import numpy as np
    if rate % fps:
        raise ValueError("Use a sample rate divisible by the frame rate")
    stride = rate // fps
    frames = np.pad(samples, (0, (-len(samples)) % stride)).reshape(-1, stride)
    return np.minimum(1, 3.2*np.sqrt((frames**2).mean(axis=1))).tolist()


def draw_meter(canvas, values, index, color):
    for i, amplitude in enumerate(meter_window(values, index, 11)):
        x = 756+i*8
        h = 1+round(15*amplitude)
        canvas[389-h:389+h, x:x+4] = color


def markers(shots, title="Scene"):
    boundaries = {}
    for start, end, number, *_ in shots:
        boundaries.setdefault(number, [start, end])[1] = end
    lines = [";FFMETADATA1"]
    for scene, (a, b) in boundaries.items():
        lines.extend(["[CHAPTER]", "TIMEBASE=1/1000", f"START={a}",
                      f"END={b}", f"title={title} {scene:02d}"])
    return "\n".join(lines)+"\n"


def progress_width(index, total, width):
    return min(width, round((index+1)*width/total))

