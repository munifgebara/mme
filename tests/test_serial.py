import unittest
from mme import serial as s


class SerialTests(unittest.TestCase):

    def block(self, a, b, who="A", scene=1):
        return dict(inicio_ms=a, fim_ms=b, personagem=who, cena=scene)

    def test_alignment(self):
        rows = [self.block(0, 3), self.block(3, 5)]
        self.assertEqual(s.validate_blocks(rows, 5), (rows, 5))
        with self.assertRaises(ValueError):
            s.validate_blocks(rows, 4)
        with self.assertRaises(ValueError):
            s.validate_blocks(rows[::-1], 6)


    def test_speakers(self):
        rows = [self.block(0, 10), self.block(11, 19, "B")]
        cues = [(4, 8, "one"), (9, 17, "two"), (19, 20, "...")]
        self.assertEqual([x[-1] for x in s.speakers(rows, cues)], ["A", "B", None])


    def test_scene_cuts(self):
        rows = [self.block(50, 900), self.block(24000, 30000, scene=2)]
        shots = s.shot_list(rows, 31000, {1: ["a", "b"], 2: ["c"]})
        self.assertEqual([r[3] for r in shots], ["a", "b", "c"])
        self.assertEqual([r[0] for r in shots], [0, 12000, 24000])
        self.assertRaises(ValueError, s.shot_list, rows, 31000, {1: ["a"]})


    def test_continuous_camera(self):
        args = (1920, 1080), (960, 540), (.25, .6)
        for t in (0, .2, .5, .99, 1):
            scale, x, y = s.camera(*args, t)
            self.assertAlmostEqual(x+240*scale, 480)
            self.assertAlmostEqual(y+324*scale, 648)
            self.assertAlmostEqual(s.camera(*args, 1-t, True)[0], scale)
        self.assertNotEqual(s.camera(*args, .5)[1] % 1, 0)


    def test_caption_fit(self):
        measure = lambda t, h: len(t)*h
        size, lines = s.fit("good day good day", 160, measure)
        self.assertEqual((size, lines), (20, ["good day", "good day"]))
        self.assertRaises(ValueError, s.fit, "longword", 20, measure)


    def test_frame(self):
        self.assertEqual(s.portrait_box((800, 600), (2, 1), (1, 0), .5),
                         (400, 0, 800, 200))
        self.assertIsNone(s.portrait_for("missing", {"A": 1}))
        self.assertRaises(ValueError, s.portrait_box, (5, 5), (1, 1), (1.1, 0), .8)


    def test_voice_levels(self):
        row = dict(self.block(10, 100), voz="X")
        a, b, gain = next(s.gain_spans([row], {"X": -6}, 44100))
        self.assertEqual((a, b), (441, 4410))
        self.assertAlmostEqual(gain, .501, places=3)
        with self.assertRaises(ValueError):
            next(s.gain_spans([row], {"X": 18}, 1000))


    def test_opener(self):
        self.assertEqual(s.opener(0, 6000), (255, 36))
        self.assertEqual(s.opener(900, 6000), (255, 0))
        self.assertEqual(s.opener(4200, 6000), (0, 0))
        self.assertLess(s.opener(900, 1000)[0], 255)


    def test_crossfade(self):
        self.assertEqual(s.blend_weight(0, "a", "a"), 1)
        self.assertEqual(s.blend_weight(210, "a", "b"), .5)
        self.assertEqual(s.blend_weight(900, "a", "b"), 1)


    def test_meter_guards(self):
        self.assertEqual(s.meter_window([1, 2, 3], 0, 2), [0, 0, 1, 2, 3])
        self.assertEqual(s.meter_window([1, 2, 3], 2, 1), [2, 3, 0])


    def test_navigation(self):
        meta = s.markers([(0, 4, 1), (4, 8, 1), (8, 12, 2)])
        self.assertEqual(meta.count("[CHAPTER]"), 2)
        self.assertIn("START=0\nEND=8", meta)
        self.assertIn("START=8\nEND=12", meta)
        self.assertEqual(s.progress_width(9, 10, 240), 240)


    def test_speaker_binding(self):
        cue = (0, 30, "Hello", "B")
        self.assertEqual(s.caption_state(cue, "N"), ("B", "Hello", True))
        self.assertEqual(s.caption_state(None, "N"), ("N", "", False))
        self.assertFalse(s.caption_state((30, 60, "Once", "N"), "N")[2])


    def test_photo_reveal(self):
        points = [((0, 0), (10, 4)), ((2, 4), (30, 8))]
        self.assertEqual(list(s.connections(0, points)), [])
        self.assertEqual(list(s.connections(.25, points)), [((0, 0), (5, 2))])
        self.assertEqual(list(s.connections(1, points)), points)


    def test_batch_clock_and_inputs(self):
        import tempfile
        from pathlib import Path
        self.assertEqual(s.frame_count(1000, 12), 12)
        self.assertRaises(ValueError, s.frame_count, 1000, 17)
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)/"art"
            src.write_bytes(b"before")
            key = s.signature([src], {"fps": 12})
            self.assertNotEqual(key, s.signature([src], {"fps": 15}))
            src.write_bytes(b"after")
            self.assertNotEqual(key, s.signature([src], {"fps": 12}))



    def test_round_trip_and_resume(self):
        import json
        import os
        import shutil
        import subprocess
        import tempfile
        from importlib.util import find_spec
        from pathlib import Path
        from unittest.mock import patch
        from mme.sync import write_srt

        if any(find_spec(lib) is None for lib in ("cv2", "PIL", "numpy")):
            self.skipTest("Install the serial extra for the render test")
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("FFmpeg and FFprobe required")
        fonts = [os.getenv("MME_FONT", ""),
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"]
        font = next((f for f in fonts if Path(f).is_file()), None)
        if not font:
            self.skipTest("Set MME_FONT to a TrueType font")
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root/"C01"
            folder.mkdir()
            image = root/"panel.png"
            Image.new("RGB", (800, 450), "#349fcb").save(image)
            rows = [dict(self.block(0, 900), voz="A"), dict(self.block(1000, 2000, "B", 2), voz="B")]
            (folder/"fonte.json").write_text(json.dumps({"duracao_ms": 2000}))
            (folder/"linha_do_tempo.json").write_text(json.dumps({"blocos": rows}))
            write_srt(folder/"legendas.srt", [(0, 900, "One"), (1000, 2000, "Two")])
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "anullsrc=r=44100:cl=mono", "-t", "2", str(folder/"C01.mp3")],
                           check=True)
            params = dict(folder=folder, output=root/"comic.mp4", images={"x": image},
                          artwork={1: ["x"], 2: ["x"]}, portraits={"B": ("x", (.5, .5), .7)},
                          font=font, levels={"B": -2}, title="Example", number=1, narrator="A")
            record = s.encode(**params)
            self.assertEqual((record["frames"], record["scenes"], record["cues"]), (24, 2, 2))
            with patch("subprocess.Popen", side_effect=AssertionError("Unexpected rerender")):
                self.assertEqual(record, s.encode(**params))
            with self.assertRaises(FileExistsError):
                s.encode(**dict(params, title="Another title"))
