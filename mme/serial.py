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

