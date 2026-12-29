import unittest

from mme.comic import Panel
from mme.poses import Camera, draw_pose, split_speech


class PoseTest(unittest.TestCase):
    def test_projection(self):
        cam = Camera(1600, 900, 12, (1, 2), (0.25, 0.5))
        self.assertEqual(cam.project(0, 400, 450), (320, 360))
        self.assertEqual(cam.project(11, 400, 450), (640, 360))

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
