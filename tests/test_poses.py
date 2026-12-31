import unittest

from mme.comic import Panel
from mme.poses import Camera, draw_pose, split_speech


class PoseTest(unittest.TestCase):
    def test_projection(self):
        cam = Camera(1600, 900, 12, (1, 2), (0.25, 0.5))
        self.assertEqual(cam.project(0, 400, 450), (320, 360))
        self.assertEqual(cam.project(11, 400, 450), (640, 360))

    def test_zoom_keeps_constant_speed(self):
        cam = Camera(1920, 1080, 25, (1, 1.24), (0.5, 0.5))
        steps = [1280/(cam.project(i, 1060, 540)[0]-640) for i in range(25)]
        zooms = [12.8/s*steps[0]/12.8 for s in steps]
        for a, b in zip(zooms, zooms[1:]):
            self.assertAlmostEqual(b-a, .01)

    def test_split_speech(self):
        text = "Uma pergunta simples. Você reparou no espaço vazio entre os pontos?"
        times = list(range(100, 1200, 100))
        groups = split_speech(text, times, limit=38)
        self.assertGreater(len(groups), 1)
        self.assertEqual(" ".join(line for _, line in groups), text)
        self.assertEqual(groups[0][0], 0)
        self.assertEqual(groups[1][0], 300)

    def test_pose_outside_frame(self):
        p = Panel(500)
        cam = Camera(1600, 900, 6, (2, 2), (0.5, 0.5))
        draw_pose(p, 0, 80, cam, 0, (0, 0, 5, 3, "FFCC99"), "blink")
        self.assertEqual(p.events, [])
        draw_pose(p, 0, 80, cam, 0, (800, 450, 5, 3, "FFCC99"), "blink")
        self.assertEqual(len(p.events), 2)

class SpeechTest(unittest.TestCase):
    def test_dialogue(self):
        from mme.poses import mouth_pose

        # A e B em quadro, C fora. Cada linha representa uma janela de áudio.
        for who, amplitude, thought, expected in [
            ("A", 5000, False, ("open", None)),
            ("B", 2000, False, (None, "mid")),
            ("C", 5000, False, (None, None)),
            ("A", 0, False, (None, None)),
            ("B", 5000, True, (None, None)),
        ]:
            samples = [amplitude, -amplitude] * 500
            actual = tuple(mouth_pose(c, who, samples, thought=thought) for c in "AB")
            self.assertEqual(actual, expected)
        self.assertEqual(mouth_pose("A", "A", [2000], override="open"), "open")
        self.assertIsNone(mouth_pose("A", "A", [5000], override="closed"))
        self.assertIsNone(mouth_pose("A", "A", [0], override="open"))
