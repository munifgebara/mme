"""Private delivery artifacts for a portable folder of episodes."""
from hashlib import file_digest
from pathlib import Path


def _movies(files):
    paths = [Path(p) for p in files]
    if not paths or len({p.name.casefold() for p in paths}) != len(paths):
        raise ValueError("Expected distinct movie names")
    for p in paths:
        if p.suffix.lower() != ".mp4" or any(c in p.name for c in "\r\n\\"):
            raise ValueError("Invalid movie name")
        if not p.is_file() or not p.stat().st_size:
            raise ValueError("Missing or empty movie")
    return paths


def checksums(files, output):
    """Write sha256sum-compatible binary entries without revealing source directories."""
    entries = []
    for path in _movies(files):
        with path.open("rb") as f:
            digest = file_digest(f, "sha256").hexdigest()
        entries.append(f"{digest} *{path.name}\n")
    with Path(output).open("x", encoding="utf-8", newline="\n") as f:
        f.writelines(entries)


def playlist(entries, output):
    """Write an ordered UTF-8 playlist of (mp4 path, title, duration in ms)."""
    rows = list(entries)
    paths = _movies(row[0] for row in rows)
    output = Path(output)
    lines = ["#EXTM3U\n"]
    for path, (_, title, ms) in zip(paths, rows):
        if path.parent.resolve() != output.parent.resolve():
            raise ValueError("Keep the playlist next to the episodes")
        if type(ms) is not int or ms < 1:
            raise ValueError("Expected a positive duration in milliseconds")
        label = " ".join(title.split())
        if not label:
            raise ValueError("Missing episode title")
        lines.append(f"#EXTINF:{ms/1000:.3f},{label}\n./{path.name}\n")
    with output.open("x", encoding="utf-8", newline="\n") as f:
        f.writelines(lines)
