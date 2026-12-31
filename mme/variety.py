"""Plan image order and framing so that a scene can reuse stills without looking static."""

# Share of common picture area above which two framings read as the same shot.
SAME = .7
# Zoom change per second, so that short and long shots move at the same pace.
PACE = .015


def schedule(count, images, hold=3):
    """Advance through images in story order and cut away after `hold` shots."""
    images = list(images)
    if count < 1 or hold < 1 or not images or len(set(images)) != len(images):
        raise ValueError("Expected shots, distinct images and a positive hold")
    order, run = [], 0
    for k in range(count):
        main = min(len(images)-1, k*len(images)//count)
        pick = main
        if order and order[-1] == main and run >= hold and len(images) > 1:
            # Look back at what the scene already showed. At the start, look ahead.
            pick = main-1 if main else 1
        run = run+1 if order and order[-1] == pick else 1
        order.append(pick)
    return [images[i] for i in order]


def beats(rows, split, longest=8000, shortest=1800):
    """Group caption cues into shots, also inside a long narration block.

    `rows` need `personagem`. `split(row)` yields (start, end, text) cues.
    Return lists of (row, start, end, text). Rows by NARRADOR may share a shot
    with one speaking character. Two characters never share one.
    """
    if not 0 < shortest <= longest:
        raise ValueError("Expected 0 < shortest <= longest")
    result, current, who = [], [], None
    for row in rows:
        speaker = None if row["personagem"].strip().upper() == "NARRADOR" else row["personagem"]
        for start, end, text in split(row):
            if current:
                length = start-current[0][1]
                new_voice = speaker and who and speaker != who
                full = end-current[0][1] > longest
                turn = speaker != who and end-start >= shortest
                if new_voice or (length >= shortest and (full or turn)):
                    result.append(current)
                    current, who = [], None
            current.append((row, start, end, text))
            who = who or speaker
    if current:
        result.append(current)
    return result


def window(zoom, focus):
    """Return the visible (left, top, size) of a 16:9 still, clamped like the renderer."""
    return *(min(1-1/zoom, max(0, p-.5/zoom)) for p in focus), 1/zoom


def overlap(a, b):
    """Intersection over union of two (zoom, focus) framings."""
    (ax, ay, an), (bx, by, bn) = window(*a), window(*b)
    w = max(0, min(ax+an, bx+bn)-max(ax, bx))
    h = max(0, min(ay+an, by+bn)-max(ay, by))
    return w*h/(an*an+bn*bn-w*h)


def cropped(faces, zoom, focus):
    """Count heads cut by the frame. Points mark mouths, so allow more room above."""
    left, top, size = window(zoom, focus)
    count = 0
    for x, y in faces.values():
        box = max(0, x-.06), max(0, y-.13), min(1, x+.06), min(1, y+.05)
        width = min(box[2], left+size)-max(box[0], left)
        height = min(box[3], top+size)-max(box[1], top)
        area = max(0, width)*max(0, height)
        count += 1e-9 < area < (box[2]-box[0])*(box[3]-box[1])-1e-9
    return count


def _candidates(faces, speaker):
    if speaker in faces:
        x, y = faces[speaker]
        side = .08 if x < .5 else -.08
        for zoom, shift in ((1.5, 0), (1.22, side), (1.8, 0), (1.35, side), (1.35, -side),
                            (1.65, -side)):
            yield (zoom, zoom), (min(1, max(0, x+shift)), min(1, y+.12)), None
        yield (1, 1), (.5, .5), None
        return
    yield (1, 1.07), (.5, .5), None
    points = sorted(faces.values()) or [(.3, .42), (.7, .42)]
    for x, y in points:
        yield (1.5, 1.6), (x, min(1, y+.1)), None
    yield (1.35, 1.35), (.3, .5), (.7, .5)
    for x, y in points:
        yield (1.28, 1.2), (x, min(1, y+.15)), None
    yield (1.35, 1.35), (.7, .55), (.3, .55)
    yield (1.18, 1), (.5, .5), None


def framings(shots):
    """Return zoom, focus and optional focus_end for each shot.

    A shot has `image`, optional `faces` ({id: (x, y)} in panel fractions),
    optional `speaker`, optional `length` in ms, which sets the zoom from a common
    pace, and optional `limit`, the largest zoom its file supports.
    Speech keeps a still camera so that balloon tails stay on the mouth.
    """
    history, result = {}, []
    for shot in shots:
        limit = max(1, shot.get("limit", 10))
        past = history.setdefault(shot["image"], [])
        ranked = []
        for i, (zoom, focus, end) in enumerate(_candidates(shot.get("faces") or {},
                                                         shot.get("speaker"))):
            if "length" in shot and zoom[0] != zoom[1]:
                change = min(.12, PACE*shot["length"]/1000)
                zoom = zoom[0], max(1, zoom[0]*(1+change if zoom[1] > zoom[0] else 1-change))
            zoom = tuple(min(limit, z) for z in zoom)
            start, stop = (zoom[0], focus), (zoom[1], end or focus)
            # Recent framings matter most. Older ones may return later.
            cost = max((overlap(start, old)/(age+1) for age, old in enumerate(reversed(past[-4:]))),
                       default=0)
            # A fresh angle is not worth half a head at the edge of the frame.
            cost += .4*max(cropped(shot.get("faces") or {}, *view) for view in (start, stop))
            ranked.append((round(cost, 6), i, zoom, focus, end, stop))
        _, _, zoom, focus, end, stop = min(ranked)
        past.append(stop)
        item = dict(zoom=list(zoom), focus=list(focus))
        if end and zoom[0] > 1:
            item["focus_end"] = list(end)
        result.append(item)
    return result


def repetition(shots):
    """Measure holds on one image and cuts that barely change the picture.

    `shots` are renderer items with `image`, `end_ms`, `zoom` and `focus`.
    """
    longest = run = last = same = 0
    before = None
    for shot in shots:
        length, last = shot["end_ms"]-last, shot["end_ms"]
        zoom, focus = shot.get("zoom", [1, 1]), shot.get("focus", [.5, .5])
        if before and before[0] == shot["image"]:
            run += length
            same += overlap(before[1], (zoom[0], focus)) >= SAME
        else:
            run = length
        longest = max(longest, run)
        before = shot["image"], (zoom[1], shot.get("focus_end", focus))
    return dict(shots=len(shots), longest_hold_ms=longest, similar_cuts=same)
