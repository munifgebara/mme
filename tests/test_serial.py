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

