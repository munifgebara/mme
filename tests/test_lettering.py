import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from examples.lettering import build
from mme.comic import Panel
from mme.lettering import Style, layout, measure
from mme.panels import Projection
from mme.render import render
from mme.timeline import load


class LetteringTest(unittest.TestCase):
    def test_speaker_binding(self):
        for x in (280, 1000):
            faces = {"A": (x, 330), "B": (1280-x, 310)}
            bubble = layout(Style(), "Fala!", "A", faces)
            self.assertEqual(bubble.tip, (x, 351))
            self.assertIsNone(layout(Style(), "Fala!", "C", faces).tip)
            self.assertIsNone(layout(Style(), "Fala!", "A", dict(faces, A=(-20, 20))).tip)
            side = layout(Style(), "Fala!", "A", dict(faces, A=(x, 624)))
            self.assertLessEqual(abs(side.tip[0]-x), 25)
            self.assertEqual(side.tip[1], 624)

    def test_safe_area(self):
        for x in (45, 600, 1235):
            s = Style()
            text = "Você viu a estação? " + "M"*48
            box = layout(s, text, "A", {"A": (x, 270)})
            self.assertGreater(len(box.lines), 1)
            for line in box.lines:
                self.assertLessEqual(measure(line, s.size), box.w-50)
            self.assertGreaterEqual(min(box.x, box.y, 1280-box.x-box.w, 720-box.y-box.h), s.margin)
        p = Panel(1000)
        p.caption(0, 1000, "Atenção! " * 12, x=1279, y=720)
        self.assertIn(r"\N", p.events[-1])
        with self.assertRaises(ValueError):
            layout(Style(), "x"*2000, "A", {})
        with self.assertRaises(ValueError):
            Style(dots=1.1)

    def test_diagonal_clip(self):
        projection = Projection(0, 0, 1, 0, 640, 60)
        self.assertIsNone(projection.project(630, 0))
        self.assertEqual(projection.project(630, 640), (630, 640))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and FFprobe")
    def test_portuguese_chart(self):
        with tempfile.TemporaryDirectory() as tmp:
            for height in (720, 1080):
                with self.subTest(height=height):
                    script = build(Path(tmp) / str(height), height)
                    out = script.with_suffix(".mp4")
                    render(load(script), out)
                    video = json.loads(subprocess.check_output([
                        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,nb_frames", "-of", "json", str(out)
                    ]))["streams"][0]
                    self.assertEqual((video["width"], video["height"]), (height*16//9, height))
                    self.assertEqual(int(video["nb_frames"]), 72)
                    # Verify dark type and paper inside the balloon at both resolutions.
                    crop = f"crop={height//3}:{height//18}:{height*2//9}:{height*11//16}"
                    pixels = subprocess.check_output([
                        "ffmpeg", "-v", "error", "-i", str(out), "-frames:v", "1",
                        "-vf", crop + ",format=gray", "-f", "rawvideo", "-"
                    ])
                    self.assertGreater(sum(x < 80 for x in pixels), len(pixels)*.02)
                    self.assertGreater(sum(x > 210 for x in pixels), len(pixels)*.55)
