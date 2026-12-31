from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from mme.inventory import artwork, inventory, main

ROWS = [dict(id=1, inicio_ms=100, fim_ms=900, cena=1, personagem="A", texto="Oi."),
        dict(id=2, inicio_ms=1000, fim_ms=4000, cena=2, personagem="B", texto="Olá."),
        dict(id=3, inicio_ms=4100, fim_ms=5000, cena=3, personagem="A", texto="Sim.")]


class InventoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_names_and_order(self):
        for name in ("C03-S02-10 — b.png", "C03-S02-02 — a.jpeg", "C04-S01-01.jpg",
                     "C03-S01-01.txt", "desktop.ini"):
            (self.root/name).touch()
        found = artwork(self.root, 3)
        self.assertEqual({k: [p.name for p in v] for k, v in found.items()},
                         {2: ["C03-S02-02 — a.jpeg", "C03-S02-10 — b.png"]})

    def test_empty_long_and_small(self):
        sizes = {"a": (610, 343), "b": (2000, 1125)}
        result = inventory(ROWS, 6000, {1: ["a"], 2: ["b"]}, 2000, size=sizes.get)
        self.assertEqual([(r["start_ms"], r["end_ms"]) for r in result],
                         [(0, 1000), (1000, 4100), (4100, 6000)])
        self.assertEqual([r["missing"] for r in result], [0, 1, 1])
        self.assertEqual([r["small"] for r in result], [["a"], [], []])

    def test_rejects_bad_input(self):
        self.assertRaises(ValueError, inventory, [], 1, {})
        self.assertRaises(ValueError, inventory, ROWS, 4000, {})
        self.assertRaises(ValueError, inventory, ROWS, 6000, {}, 0)
        self.assertRaises(ValueError, inventory, ROWS, 6000, {9: ["a"]})

    def test_command_reads_real_image_dimensions(self):
        timeline = self.root/"timeline.json"
        timeline.write_text(json.dumps(dict(blocos=ROWS)), encoding="utf-8")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=size=610x343",
                        "-frames:v", "1", "-update", "1", str(self.root/"C01-S01-01.png")], check=True)
        output = io.StringIO()
        with redirect_stdout(output):
            main([str(timeline), str(self.root), "--chapter", "1", "--json"])
        rows = json.loads(output.getvalue())
        self.assertEqual(rows[0]["small"], ["C01-S01-01.png"])
        self.assertEqual([r["images"] for r in rows], [1, 0, 0])


if __name__ == "__main__":
    unittest.main()
