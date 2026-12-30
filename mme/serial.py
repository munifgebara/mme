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


# RGB artwork stays in a single working color space until the encoder.
INK = (17, 26, 38)
GOLD = (255, 195, 59)
PAPER = (255, 244, 215)
MINT = (104, 221, 202)


def caption_state(cue, narrator):
    if cue is None:
        return narrator, "", False
    _, _, text, name = cue
    return name or narrator, text, bool(name and name != narrator)


class Page:
    """960x540 page with an independent, speaker-bound inset and a lettering rail."""

    def __init__(self, number, title, font, narrator, images, portraits, total, duration):
        import numpy as np
        from PIL import Image, ImageDraw, ImageFont
        from functools import lru_cache

        self.total, self.duration = total, duration
        self.narrator, self.title = narrator, title
        self.images, self.portraits = images, portraits
        self.font = lru_cache(maxsize=42)(lambda size: ImageFont.truetype(str(font), size))
        self.lettering = lru_cache(maxsize=8)(self._lettering)
        self.badge = lru_cache(maxsize=36)(self._badge)
        self.art = lru_cache(maxsize=8)(self._image)
        self.head = lru_cache(maxsize=32)(self._head)
        self.base = np.full((540, 960, 3), INK, np.uint8)
        self.base[::5, ::5] = (48, 57, 69)
        self.base[12:414, 12:726] = PAPER
        self.base[12:414, 736:948] = PAPER
        self.base[15:411, 739:945] = INK
        header = Image.new("RGB", (206, 67), GOLD)
        pen = ImageDraw.Draw(header)
        pen.text((10, 4), f"VOL. 01    /    {number:02d}", font=self.font(16), fill=INK)
        pen.text((9, 25), "MONLEVADE", font=self.font(26), fill=INK)
        self.base[15:82, 739:945] = header
        card = Image.new("RGB", (636, 118), INK)
        pen = ImageDraw.Draw(card)
        pen.rectangle((0, 0, 8, 118), fill=GOLD)
        pen.text((26, 12), f"CAPÍTULO  {number:02d}", font=self.font(20), fill=GOLD)
        label = title.upper()
        size = next(i for i in range(44, 9, -1) if self.width(label, i) <= 590)
        pen.text((24, 49), label, font=self.font(size), fill=PAPER)
        self.card = np.asarray(card)

    def width(self, text, size):
        return self.font(size).getlength(text)

    def _image(self, key):
        import numpy as np
        from PIL import Image, ImageOps
        with Image.open(self.images[key]) as image:
            return np.array(ImageOps.exif_transpose(image).convert("RGB"))

    def _badge(self, speaker, talking):
        import numpy as np
        from PIL import Image, ImageDraw
        badge = Image.new("RGB", (206, 47), GOLD if talking else MINT)
        name = speaker.upper().replace("_", " ")
        size, lines = fit(name, 194, self.width, 22, 9)
        pen = ImageDraw.Draw(badge)
        for i, line in enumerate(lines):
            y = 22+(i-(len(lines)-1)/2)*(size+1)
            pen.text((103, y), line, anchor="mm", font=self.font(size), fill=INK)
        return np.asarray(badge)

    def _lettering(self, text, talking):
        import numpy as np
        from PIL import Image, ImageDraw
        panel = Image.new("RGB", (936, 96), INK)
        pen = ImageDraw.Draw(panel)
        paper = (255, 253, 244) if talking else PAPER
        pen.rounded_rectangle((0, 0, 935, 95), radius=25 if talking else 2, fill=paper)
        for x in range(19, 51, 8):
            for y in range(14, 86, 8):
                pen.ellipse((x, y, x+3, y+3), fill=(219, 178, 96))
        if text:
            size, lines = fit(text, 848, self.width)
            for i, line in enumerate(lines):
                y = 46+(i-(len(lines)-1)/2)*(size+6)
                pen.text((486, y), line, anchor="mm", font=self.font(size), fill=INK)
        return np.asarray(panel)

    def _head(self, name):
        key, point, area = self.portraits[name]
        return still(self.art(key), (206, 223), point, area)

    def compose(self, view, cue, ms, values, index, detail):
        frame = self.base.copy()
        frame[15:411, 15:723] = view
        name, text, talking = caption_state(cue, self.narrator)
        portrait = portrait_for(name, self.portraits) if talking else None
        frame[88:311, 739:945] = self.head(name) if portrait else detail
        frame[317:364, 739:945] = self.badge(name, talking)
        frame[426:522, 12:948] = self.lettering(text, talking)
        if talking:
            for j in range(16):
                frame[410+j, 825-j:826+j] = (255, 253, 244)
        draw_meter(frame, values, index, GOLD if talking else MINT)
        draw_opener(frame, self.card, ms, self.duration)
        frame[530:535, 12:12+progress_width(index, self.total, 936)] = GOLD
        return frame


def connections(phase, points):
    """Reveal correspondence lines in sequence on a split photo board."""
    for i, (start, end) in enumerate(points):
        u = ease(phase*len(points)-i)
        if u:
            yield start, tuple(round(x+(y-x)*u) for x, y in zip(start, end))


def evidence(view, pair, phase, points):
    import cv2
    for offset, photo in zip((6, 362), pair):
        view[8:388, offset:offset+340] = PAPER
        view[16:355, offset+8:offset+332] = photo
        cv2.rectangle(view, (offset+9, 365), (offset+65, 374), INK, -1)
    for start, end in connections(phase*1.5, points):
        cv2.line(view, start, end, INK, 5, cv2.LINE_AA)
        cv2.line(view, start, end, GOLD, 2, cv2.LINE_AA)
        for point in (start, end):
            cv2.circle(view, point, 8, INK, -1, cv2.LINE_AA)
            cv2.circle(view, point, 5, GOLD, -1, cv2.LINE_AA)


def still(image, target, point, fraction):
    import cv2
    h, w = image.shape[:2]
    x, y, r, b = portrait_box((w, h), target, point, fraction)
    return cv2.resize(image[y:b, x:r], target, interpolation=cv2.INTER_AREA)


def frame_count(duration, fps):
    if fps <= 0 or 44100 % fps:
        raise ValueError("Frame rate must divide 44100")
    return max(1, round(duration*fps/1000))


def frames(page, shots, cues, values, fps, focus, boards):
    """Sample each shot on the same clock as the audio and caption tracks."""
    import cv2
    import numpy as np
    cursor = 0
    last = prev = None
    target = (708, 396)
    for start, stop, scene, key, seq in shots:
        art = page.art(key)
        paths = focus.get(key, [(.5, .42), (.3, .46), (.7, .45)])
        point = paths[seq % len(paths)]
        other = paths[(seq+1) % len(paths)]
        detail = still(art, (206, 223), other, .62)
        board = boards.get(scene) if seq % 3 == 1 else None
        if board:
            pair = [still(page.art(k), (324, 339), p, .83) for k, p in board["photos"]]
        for i in range(round(start*fps/1000), round(stop*fps/1000)):
            ms = i*1000/fps
            while cursor < len(cues) and cues[cursor][1] <= ms:
                cursor += 1
            cue = cues[cursor] if cursor < len(cues) and cues[cursor][0] <= ms else None
            phase = (ms-start)/(stop-start)
            if board:
                view = np.full((396, 708, 3), INK, np.uint8)
                evidence(view, pair, phase, board["points"])
            else:
                h, w = art.shape[:2]
                z, x, y = camera((w, h), target, point, phase, seq % 2, .115)
                factor = (1, .77, .87, .68)[seq % 4]
                x += (1-factor)*z*target[0]*point[0]
                y += (1-factor)*z*target[1]*point[1]
                matrix = np.float32([[z*factor, 0, x], [0, z*factor, y]])
                view = cv2.warpAffine(art, matrix, target,
                                      flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                      borderMode=cv2.BORDER_REPLICATE)
            dissolve(view, last, ms-start, prev, seq)
            yield page.compose(view, cue, ms, values, i, detail)
            if i+1 == round(stop*fps/1000):
                last, prev = view, seq


def signature(paths, settings):
    import hashlib
    h = hashlib.sha256(json.dumps(settings, sort_keys=True).encode())
    for path in paths:
        with Path(path).open("rb") as f:
            while chunk := f.read(1024*1024):
                h.update(len(chunk).to_bytes(4, "big"))
                h.update(chunk)
    return h.hexdigest()


def encode(folder, output, images, artwork, portraits, font, levels, *,
           number, title, focus=None, boards=None, narrator="NARRADOR",
           fps=12, scene_title="Cena", preview=None, notify=None):
    """Encode a chapter with optional frame previews and a validated resume marker."""
    import cv2
    import numpy as np
    import subprocess
    from tempfile import TemporaryDirectory
    from types import SimpleNamespace
    from .sync import read_srt, verify_mp4

    cv2.setNumThreads(1)
    output = Path(output)
    folder = Path(folder)
    output.parent.mkdir(exist_ok=True, parents=True)
    audio = folder / (folder.name+".mp3")
    subtitles = folder / "legendas.srt"
    rows, duration = chapter(folder)
    total = frame_count(duration, fps)
    shots = shot_list(rows, duration, artwork)
    cues = list(speakers(rows, read_srt(subtitles)))
    keys = sorted({s[3] for s in shots} | {r[0] for r in portraits.values()} |
                  {k for b in (boards or {}).values() for k, _ in b["photos"]})
    paths = [__file__, audio, subtitles, font, folder/"linha_do_tempo.json",
             folder/"fonte.json", *(images[k] for k in keys)]
    token = signature(paths, [number, title, levels, artwork, portraits, focus,
                              boards, narrator, fps, scene_title])
    marker = output.with_suffix(".verified.json")
    if marker.is_file() and output.is_file():
        record = json.loads(marker.read_bytes())
        if record["signature"] == token and record["size"] == output.stat().st_size:
            return record
    page = Page(number, title, font, narrator, images, portraits, total, duration)
    with TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        pcm = tmp/"voice.f32"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(audio),
                        "-ac", "1", "-ar", "44100", "-f", "f32le", str(pcm)], check=True)
        samples = np.memmap(pcm, dtype="<f4", mode="r+")
        if abs(len(samples)/44.1-duration) > 50:
            raise ValueError("Audio and script lengths differ")
        mix_voice(samples, rows, levels, 44100)
        values = waveform(samples, 44100, fps)
        samples.flush()
        del samples
        meta = tmp/"scenes.txt"
        meta.write_text(markers(shots, scene_title), encoding="utf-8")
        movie = tmp/"chapter.mp4"
        args = ["ffmpeg", "-nostdin", "-v", "error", "-f", "rawvideo", "-pix_fmt",
                "yuv420p", "-s", "960x540", "-r", str(fps), "-i", "pipe:0",
                "-f", "f32le", "-ar", "44100", "-ac", "1", "-i", str(pcm),
                "-i", str(subtitles), "-f", "ffmetadata", "-i", str(meta),
                "-map", "0:v", "-map", "1:a", "-map", "2:s", "-map_chapters", "3",
                "-c:v", "libx264", "-threads:v", "2", "-preset", "veryfast",
                "-crf", "21", "-g", str(3*fps), "-c:a", "aac", "-b:a", "112k",
                "-c:s", "mov_text", "-metadata:s:s:0", "language=por",
                "-disposition:s:0", "0", "-metadata", "title="+title,
                "-movflags", "+faststart", str(movie)]
        with subprocess.Popen(args, stdin=subprocess.PIPE) as proc:
            stream = frames(page, shots, cues, values, fps, focus or {}, boards or {})
            for index, rgb in enumerate(stream):
                if preview:
                    preview(index, rgb, fps)
                proc.stdin.write(cv2.cvtColor(rgb, cv2.COLOR_RGB2YUV_I420))
                if notify and index % (fps*60) == 0:
                    notify(index, total)
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("Encoder failed")
        timeline = SimpleNamespace(frames=total, fps=fps, audio=audio, subtitles=subtitles,
                                   subtitle_offset_ms=0)
        error = verify_mp4(movie, timeline)
        chapters = json.loads(subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_chapters", "-of", "json", str(movie)]
        ))["chapters"]
        if len(chapters) != len({s[2] for s in shots}):
            raise ValueError("Scene marker count mismatch")
        if output.exists():
            raise FileExistsError(f"Choose a new destination for changed inputs: {output}")
        import shutil
        part = output.with_suffix(".part")
        shutil.copyfile(movie, part)
        if part.stat().st_size != movie.stat().st_size:
            raise OSError("Truncated output")
        part.replace(output)
        record = dict(signature=token, size=output.stat().st_size, frames=total, fps=fps,
                      scenes=len(chapters), cues=len(cues), duration_ms=duration,
                      worst_sync_ms=round(error, 4))
        marker.write_text(json.dumps(record), encoding="utf-8")
        return record

