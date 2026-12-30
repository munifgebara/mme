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

