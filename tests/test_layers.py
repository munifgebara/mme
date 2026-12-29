import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from mme.comic import Panel
from mme.render import render
from mme.sync import verify_mp4
from mme.timeline import load


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg and FFprobe")
class LayerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name, color in (("red", "FF0000"), ("blue", "0000FF")):
            p = Panel(100)
            p.rect(0, 100, 8, 8, 80, 20, color)
            p.sprite(self.root / (name + ".png"), 96, 36)
        p = Panel(100)
        p.rect(0, 100, 0, 0, 128, 72, "000000")
        p.sprite(self.root / "base.png", 128, 72)
        self.key = dict(frame=0, x=200, y=200)
        self.plane = dict(image="red.png", keyframes=[self.key])

    def plan(self, layers, **more):
        path = self.root / "test.json"
        shot = dict(image="base.png", end_ms=1000, layers=layers, **more)
        path.write_text(json.dumps(dict(version=1, fps=12, shots=[shot])))
        return load(path)

    def test_bad_values(self):
        for change in (dict(image="red.jpg"), dict(depth=True), dict(anchor=[1.1, 0]),
                       dict(start_frame=-1), dict(start_frame=6, end_frame=6),
                       dict(end_frame=13), dict(keyframes=[]), dict(parallax=-1),
                       dict(keyframes=[self.key, self.key]), dict(keyframes=[dict(self.key, scale=0)]),
                       dict(keyframes=[dict(self.key, frame=12)]),
                       dict(keyframes=[dict(self.key, ease="sine")]), dict(extra=0)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.plan([{**self.plane, **change}])
        with self.assertRaises(ValueError):
            self.plan([], camera=[self.key])

    def frames(self, plan):
        path = self.root / "out.mp4"
        render(plan, path)
        self.assertLessEqual(verify_mp4(path, plan), 1000/plan.fps)
        data = subprocess.check_output([
            "ffmpeg", "-v", "error", "-i", str(path), "-vf", "crop=400:400:0:0,format=rgb24",
            "-f", "rawvideo", "-"
        ])
        size = 400 * 400 * 3
        self.assertEqual(len(data), size * plan.frames)
        return [data[i:i+size] for i in range(0, len(data), size)]

    def test_pivot_and_aspect(self):
        # The left end is the pivot. Check real pixels after H.264 decoding.
        keys = [dict(self.key, ease="hold"), dict(self.key, frame=3),
                dict(self.key, frame=11, rotation=90, scale=2)]
        frames = self.frames(self.plan([dict(self.plane, anchor=[8/96, .5], keyframes=keys)]))

        def box(frame):
            points = [divmod(i, 400) for i, red in enumerate(frame[::3]) if red > 128]
            ys, xs = zip(*points)
            return min(xs), min(ys), max(xs)+1, max(ys)+1

        for idx, target in [(0, (200, 190, 280, 210)), (3, (200, 190, 280, 210)),
                            (11, (180, 200, 220, 360))]:
            for measured, expected in zip(box(frames[idx]), target):
                self.assertAlmostEqual(measured, expected, delta=2)

    def test_hold_then_ease(self):
        keys = [dict(self.key, ease="hold"), dict(self.key, frame=3, x=100),
                dict(self.key, frame=11, x=300)]
        frames = self.frames(self.plan([dict(self.plane, keyframes=keys)]))

        def center(i):
            columns = [j % 400 for j, value in enumerate(frames[i][::3]) if value > 128]
            return (min(columns)+max(columns)+1) / 2

        for idx, x in [(0, 200), (2, 200), (3, 100), (4, 108), (7, 200), (11, 300)]:
            self.assertAlmostEqual(center(idx), x, delta=2)

    def test_visibility_parallax_and_depth(self):
        front = dict(self.plane, depth=2, start_frame=2, end_frame=8, parallax=1,
                     keyframes=[dict(self.key, frame=2)])
        back = dict(self.plane, depth=1, image="blue.png", parallax=0)
        camera = [dict(frame=0, x=0, y=0, ease="linear"), dict(frame=11, x=110, y=0)]
        frames = self.frames(self.plan([front, back], camera=camera))

        def pixel(i, x, channel):
            return frames[i][(200*400+x)*3+channel]

        self.assertGreater(pixel(1, 200, 2), 220)
        self.assertGreater(pixel(2, 200, 0), 220)
        self.assertGreater(pixel(7, 130, 0), 220)
        self.assertGreater(pixel(7, 200, 2), 220)
        self.assertLess(pixel(8, 130, 0), 20)
        self.assertGreater(pixel(11, 200, 2), 220)
