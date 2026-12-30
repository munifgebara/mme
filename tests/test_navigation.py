import unittest

from mme.navigation import compare_scenes


class SceneTests(unittest.TestCase):
    def setUp(self):
        self.items = [dict(start_time="0", end_time="1.005", tags=dict(title="A")),
                      dict(start_time="1.005", end_time="2", tags=dict(title="B"))]
        self.expected = [(0, 1000, "A"), (1000, 2000, "B")]

    def test_rounding(self):
        self.assertAlmostEqual(compare_scenes(self.items, self.expected, 24), 5)

    def test_mismatch(self):
        self.assertRaises(ValueError, compare_scenes, self.items[:-1], self.expected, 24)
        for changes in (dict(start_time="1.1"), dict(end_time="1.8"), dict(tags=dict(title="A"))):
            items = [self.items[0], dict(self.items[1], **changes)]
            self.assertRaises(ValueError, compare_scenes, items, self.expected, 24)

    def test_gap(self):
        self.expected[1] = (1005, 2000, "B")
        self.assertRaises(ValueError, compare_scenes, self.items, self.expected, 24)
