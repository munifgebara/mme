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
