import unittest

from mme.proofs import project_anchors, scene_samples


class ProofTests(unittest.TestCase):
    def test_midpoints_and_short_scenes(self):
        chapters = [dict(start_time="0", end_time="2.000"),
                    dict(start_time="2", end_time="2.001")]
        self.assertEqual(list(scene_samples(chapters)), [("01  /  00:01", 1000), ("02  /  00:02", 2000)])
        self.assertRaises(ValueError, list, scene_samples(chapters, 1))
        self.assertRaises(ValueError, list, scene_samples([]))

    def test_middle_and_cropped(self):
        faces = {"a": (.5, .5), "b": (.01, .5)}
        self.assertEqual(project_anchors(faces, 2), {"a": (640, 360)})
        self.assertEqual(project_anchors(faces, 2, (0, .5)), {"b": (26, 360)})

    def test_invalid_point(self):
        with self.assertRaises(ValueError):
            project_anchors({"x": (.5, 1.04)})

    def test_proof_scale(self):
        self.assertEqual(project_anchors({"x": (.25, .75)}, size=(384, 216)),
                         {"x": (96, 162)})
